"""
-*- coding: utf-8 -*-
@File  : category.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品分类管理接口
"""

from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.models import OperationLog
from apps.audit.services import build_audit_context, create_operation_log
from apps.products.api.serializers import (
    ProductCategoryCreateSerializer,
    ProductCategoryInfoSerializer,
    ProductCategoryQuerySerializer,
    ProductCategoryUpdateSerializer,
)
from apps.products.exceptions import ProductCategoryManageError
from apps.products.models import ProductCategory
from apps.products.services import delete_product_category
from apps.rbac.permissions import HasRBACPermission
from common.api.pagination import StandardPageNumberPagination
from common.api.responses import CustomResponse


class ProductCategoryListCreateView(APIView):
    """查看和创建商品分类。"""

    permission_classes = [IsAuthenticated, HasRBACPermission]
    permission_map = {
        "GET": (
            "products.view",
            "products_taxonomy.view",
        ),
        "POST": "products.manage_taxonomy",
    }
    audit_target_type = "product_category"
    audit_target_kwarg = "category_id"

    def get(self, request):
        """搜索、筛选并分页返回商品分类。"""
        query_serializer = ProductCategoryQuerySerializer(
            data=request.query_params,
        )
        query_serializer.is_valid(raise_exception=True)

        categories = ProductCategory.objects.annotate(
            product_count=Count("products", distinct=True),
        ).order_by("sort_order", "id")
        keyword = query_serializer.validated_data.get("keyword", "")
        is_active = query_serializer.validated_data.get("is_active")

        if keyword:
            categories = categories.filter(
                Q(name__icontains=keyword)
                | Q(description__icontains=keyword)
            )

        if is_active is not None:
            categories = categories.filter(is_active=is_active)

        paginator = StandardPageNumberPagination()
        page_data = paginator.paginate_queryset(
            categories,
            request,
            view=self,
        )

        return paginator.get_paginated_response(
            ProductCategoryInfoSerializer(page_data, many=True).data,
        )

    def post(self, request):
        """创建一个普通商品分类。"""
        serializer = ProductCategoryCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        category = serializer.save(
            operator=request.user,
            audit_context=build_audit_context(request),
        )
        category.product_count = 0

        return CustomResponse(
            data=ProductCategoryInfoSerializer(category).data,
            message="商品分类创建成功。",
            status=status.HTTP_201_CREATED,
        )


class ProductCategoryDetailView(APIView):
    """查看、修改和删除商品分类。"""

    permission_classes = [IsAuthenticated, HasRBACPermission]
    permission_map = {
        "GET": (
            "products.view",
            "products_taxonomy.view",
        ),
        "PATCH": "products.manage_taxonomy",
        "DELETE": "products.manage_taxonomy",
    }
    audit_target_type = "product_category"
    audit_target_kwarg = "category_id"

    def get(self, request, category_id):
        """查看分类详情。"""
        category = get_object_or_404(
            ProductCategory.objects.annotate(
                product_count=Count("products", distinct=True),
            ),
            pk=category_id,
        )

        return CustomResponse(
            data=ProductCategoryInfoSerializer(category).data,
            message="获取商品分类成功。",
            status=status.HTTP_200_OK,
        )

    def patch(self, request, category_id):
        """修改分类基础信息或启用状态。"""
        category = get_object_or_404(ProductCategory, pk=category_id)
        serializer = ProductCategoryUpdateSerializer(
            category,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        audit_context = build_audit_context(request)

        try:
            category = serializer.save(
                operator=request.user,
                audit_context=audit_context,
            )
        except ProductCategoryManageError as exc:
            _record_category_failure(
                request=request,
                category=category,
                action="product_categories.update",
                action_name="修改商品分类",
                failure=exc,
                attempted=serializer.validated_data,
                audit_context=audit_context,
                recorded_codes={
                    "system_category_name_protected",
                    "system_category_status_protected",
                },
            )
            _raise_category_error(exc)

        category.product_count = category.products.count()

        return CustomResponse(
            data=ProductCategoryInfoSerializer(category).data,
            message="商品分类修改成功。",
            status=status.HTTP_200_OK,
        )

    def delete(self, request, category_id):
        """删除普通分类并安全处理商品分类关系。"""
        category = get_object_or_404(ProductCategory, pk=category_id)
        audit_context = build_audit_context(request)

        try:
            affected_count = delete_product_category(
                category_id=category_id,
                operator=request.user,
                audit_context=audit_context,
            )
        except ProductCategoryManageError as exc:
            _record_category_failure(
                request=request,
                category=category,
                action="product_categories.delete",
                action_name="删除商品分类",
                failure=exc,
                attempted={},
                audit_context=audit_context,
                recorded_codes={
                    "system_category_delete_protected",
                    "uncategorized_category_unavailable",
                },
            )
            _raise_category_error(exc)

        return CustomResponse(
            data={"affected_product_count": affected_count},
            message="商品分类删除成功。",
            status=status.HTTP_200_OK,
        )


def _raise_category_error(exc):
    """将分类业务异常转换为稳定 HTTP 错误。"""
    if exc.code == "product_category_not_found":
        raise NotFound(exc.message) from exc

    raise ValidationError(
        {
            "code": exc.code,
            "message": exc.message,
        }
    ) from exc


def _record_category_failure(
    *,
    request,
    category,
    action,
    action_name,
    failure,
    attempted,
    audit_context,
    recorded_codes,
):
    """记录系统分类保护等高风险业务拒绝。"""
    if failure.code not in recorded_codes:
        return

    create_operation_log(
        operator=request.user,
        module="products",
        action=action,
        action_name=action_name,
        target_type="product_category",
        target_id=category.pk,
        target_name=category.name,
        changes={"attempted": dict(attempted)},
        result=OperationLog.Result.FAILED,
        failure_code=failure.code,
        failure_message=failure.message,
        audit_context=audit_context,
    )
