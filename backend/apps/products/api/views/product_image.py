"""
-*- coding: utf-8 -*-
@File  : product_image.py
@Author: 61ackPink
@Time  : 2026/11/21
@Desc  : 商品图片关系整体替换接口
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
    ProductImageReplaceSerializer,
)
from apps.products.exceptions import ProductManageError
from apps.products.models import Product
from apps.rbac.permissions import HasRBACPermission
from common.api.responses import CustomResponse


class ProductImageUpdateView(APIView):
    """整体替换商品的有序图片关系。"""

    permission_classes = [IsAuthenticated, HasRBACPermission]
    permission_map = {"PUT": "products.update"}
    audit_target_type = "product"
    audit_target_kwarg = "product_id"

    def put(self, request, product_id):
        """使用已有公共图片资源设置商品图片和主图顺序。"""
        product = get_object_or_404(Product, pk=product_id)
        serializer = ProductImageReplaceSerializer(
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
            _record_product_image_failure(
                request=request,
                product=product,
                failure=exc,
                attempted_image_count=len(
                    serializer.validated_data["image_ids"]
                ),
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
            message="商品图片修改成功。",
            status=status.HTTP_200_OK,
        )


def _record_product_image_failure(
    *,
    request,
    product,
    failure,
    attempted_image_count,
    audit_context,
):
    """记录正常商品完整性等关键图片关系拒绝。"""
    if failure.code not in {
        "product_active_requirements_missing",
        "product_image_unavailable",
    }:
        return

    create_operation_log(
        operator=request.user,
        module="products",
        action="product_images.update",
        action_name="修改商品图片",
        target_type="product",
        target_id=product.pk,
        target_name=product.sku or product.name_zh or f"商品 {product.pk}",
        changes={
            "attempted_image_count": attempted_image_count,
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
