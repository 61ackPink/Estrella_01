"""
-*- coding: utf-8 -*-
@File  : product_status.py
@Author: 61ackPink
@Time  : 2026/11/21
@Desc  : 商品状态流转接口
"""

from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.models import OperationLog
from apps.audit.services import build_audit_context, create_operation_log
from apps.products.api.serializers import (
    ProductDetailInfoSerializer,
    ProductStatusUpdateSerializer,
)
from apps.products.exceptions import ProductManageError
from apps.products.models import Product
from apps.rbac.permissions import HasRBACPermission
from common.api.responses import CustomResponse


class ProductStatusUpdateView(APIView):
    """修改商品生命周期状态。"""

    permission_classes = [IsAuthenticated, HasRBACPermission]
    permission_map = {"PATCH": "products.change_status"}
    audit_target_type = "product"
    audit_target_kwarg = "product_id"

    def patch(self, request, product_id):
        """执行草稿、正常和停用之间的受控状态流转。"""
        product = get_object_or_404(Product, pk=product_id)
        serializer = ProductStatusUpdateSerializer(
            product,
            data=request.data,
        )
        serializer.is_valid(raise_exception=True)
        audit_context = build_audit_context(request)

        try:
            product = serializer.save(
                operator=request.user,
                audit_context=audit_context,
            )
        except ProductManageError as exc:
            _record_product_status_failure(
                request=request,
                product=product,
                failure=exc,
                target_status=serializer.validated_data["status"],
                audit_context=audit_context,
            )
            raise ValidationError(
                {
                    "code": exc.code,
                    "message": exc.message,
                    **exc.details,
                }
            ) from exc

        return CustomResponse(
            data=ProductDetailInfoSerializer(
                product,
                context={"request": request},
            ).data,
            message="商品状态修改成功。",
            status=status.HTTP_200_OK,
        )


def _record_product_status_failure(
    *,
    request,
    product,
    failure,
    target_status,
    audit_context,
):
    """记录状态流转业务拒绝，不保存无关请求内容。"""
    changes = {"attempted_status": target_status}
    if failure.details.get("missing_fields"):
        changes["missing_fields"] = failure.details["missing_fields"]

    create_operation_log(
        operator=request.user,
        module="products",
        action="products.change_status",
        action_name="修改商品状态",
        target_type="product",
        target_id=product.pk,
        target_name=product.sku or product.name_zh or f"商品 {product.pk}",
        changes=changes,
        result=OperationLog.Result.FAILED,
        failure_code=failure.code,
        failure_message=failure.message,
        audit_context=audit_context,
    )
