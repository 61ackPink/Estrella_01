"""
-*- coding: utf-8 -*-
@File  : product.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品创建修改、列表和详情查询接口
"""

import logging

from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import APIException, NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.models import OperationLog
from apps.audit.services import build_audit_context, create_operation_log
from apps.products.api.serializers import (
    ProductCreateSerializer,
    ProductDetailInfoSerializer,
    ProductListInfoSerializer,
    ProductQuerySerializer,
    ProductUpdateSerializer,
)
from apps.products.exceptions import ProductManageError
from apps.products.models import Product
from apps.products.services import delete_product, get_product_queryset
from apps.rbac.permissions import HasRBACPermission
from common.api.pagination import StandardPageNumberPagination
from common.api.responses import CustomResponse


logger = logging.getLogger(__name__)


class ProductDeleteFailed(APIException):
    """商品删除发生未预期内部异常。"""

    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    default_detail = {
        "code": "product_delete_failed",
        "message": "商品删除失败，请稍后重试。",
    }
    default_code = "product_delete_failed"


class ProductListView(APIView):
    """分页查看商品主档。"""

    permission_classes = [IsAuthenticated, HasRBACPermission]
    permission_map = {
        "GET": "products.view",
        "POST": "products.create",
    }
    audit_target_type = "product"
    audit_target_kwarg = "product_id"

    def get(self, request):
        """搜索、筛选并分页返回商品普通信息。"""
        query_serializer = ProductQuerySerializer(
            data=request.query_params,
        )
        query_serializer.is_valid(raise_exception=True)
        products = get_product_queryset(
            filters=query_serializer.validated_data,
        )
        paginator = StandardPageNumberPagination()
        page_data = paginator.paginate_queryset(
            products,
            request,
            view=self,
        )

        return paginator.get_paginated_response(
            ProductListInfoSerializer(
                page_data,
                many=True,
                context={"request": request},
            ).data,
        )

    def post(self, request):
        """创建固定为草稿状态的商品主档。"""
        serializer = ProductCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        product = serializer.save(
            operator=request.user,
            audit_context=build_audit_context(request),
        )

        return CustomResponse(
            data=ProductDetailInfoSerializer(
                product,
                context={"request": request},
            ).data,
            message="商品创建成功。",
            status=status.HTTP_201_CREATED,
        )


class ProductDetailView(APIView):
    """查看单个商品主档普通信息。"""

    permission_classes = [IsAuthenticated, HasRBACPermission]
    permission_map = {
        "GET": "products.view",
        "PATCH": "products.update",
        "DELETE": "products.delete",
    }
    audit_target_type = "product"
    audit_target_kwarg = "product_id"

    def get(self, request, product_id):
        """返回商品普通字段和公开关系，不读取敏感资料。"""
        product = get_object_or_404(
            get_product_queryset(),
            pk=product_id,
        )

        return CustomResponse(
            data=ProductDetailInfoSerializer(
                product,
                context={"request": request},
            ).data,
            message="获取商品详情成功。",
            status=status.HTTP_200_OK,
        )

    def patch(self, request, product_id):
        """局部修改商品普通字段、分类或标签。"""
        product = get_object_or_404(Product, pk=product_id)
        serializer = ProductUpdateSerializer(
            product,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        audit_context = build_audit_context(request)

        try:
            product = serializer.save(
                operator=request.user,
                audit_context=audit_context,
            )
        except ProductManageError as exc:
            _record_product_failure(
                request=request,
                product=product,
                failure=exc,
                attempted_fields=sorted(serializer.validated_data),
                audit_context=audit_context,
            )
            _raise_product_error(exc)

        return CustomResponse(
            data=ProductDetailInfoSerializer(
                product,
                context={"request": request},
            ).data,
            message="商品修改成功。",
            status=status.HTTP_200_OK,
        )

    def delete(self, request, product_id):
        """删除没有受保护业务关联的商品。"""
        product = get_object_or_404(Product, pk=product_id)
        audit_context = build_audit_context(request)

        try:
            snapshot = delete_product(
                product_id=product.pk,
                operator=request.user,
                audit_context=audit_context,
            )
        except ProductManageError as exc:
            _record_product_delete_failure(
                request=request,
                product=product,
                failure_code=exc.code,
                failure_message=exc.message,
                audit_context=audit_context,
            )
            _raise_product_error(exc)
        except Exception as exc:
            logger.exception(
                "商品删除发生未预期异常，product_id=%s，user_id=%s",
                product.pk,
                request.user.pk,
            )
            _record_product_delete_failure(
                request=request,
                product=product,
                failure_code="product_delete_failed",
                failure_message="商品删除发生内部异常。",
                audit_context=audit_context,
            )
            raise ProductDeleteFailed() from exc

        return CustomResponse(
            data={"deleted_product_id": snapshot["id"]},
            message="商品删除成功。",
            status=status.HTTP_200_OK,
        )


def _raise_product_error(exc):
    """将商品业务异常转换为稳定 HTTP 错误。"""
    if exc.code == "product_not_found":
        raise NotFound(exc.message) from exc

    raise ValidationError(
        {
            "code": exc.code,
            "message": exc.message,
            **exc.details,
        }
    ) from exc


def _record_product_failure(
    *,
    request,
    product,
    failure,
    attempted_fields,
    audit_context,
):
    """记录商品完整性和系统分类缺失等关键业务拒绝。"""
    if failure.code not in {
        "product_active_requirements_missing",
        "uncategorized_category_unavailable",
    }:
        return

    create_operation_log(
        operator=request.user,
        module="products",
        action="products.update",
        action_name="修改商品",
        target_type="product",
        target_id=product.pk,
        target_name=product.sku or product.name_zh or f"商品 {product.pk}",
        changes={
            "attempted_fields": attempted_fields,
            **(
                {"missing_fields": failure.details["missing_fields"]}
                if failure.details.get("missing_fields")
                else {}
            ),
        },
        result=OperationLog.Result.FAILED,
        failure_code=failure.code,
        failure_message=failure.message,
        audit_context=audit_context,
    )


def _record_product_delete_failure(
    *,
    request,
    product,
    failure_code,
    failure_message,
    audit_context,
):
    """尽力记录不含附件位置和请求内容的商品删除失败。"""
    try:
        create_operation_log(
            operator=request.user,
            module="products",
            action="products.delete",
            action_name="删除商品",
            target_type="product",
            target_id=product.pk,
            target_name=(
                product.sku
                or product.name_zh
                or f"商品 {product.pk}"
            ),
            changes={"attempted_status": product.status},
            result=OperationLog.Result.FAILED,
            failure_code=failure_code,
            failure_message=failure_message,
            audit_context=audit_context,
        )
    except Exception:
        logger.exception(
            "商品删除失败日志写入失败，product_id=%s，user_id=%s",
            product.pk,
            request.user.pk,
        )
