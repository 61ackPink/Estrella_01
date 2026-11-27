"""
-*- coding: utf-8 -*-
@File  : product_sensitive.py
@Author: 61ackPink
@Time  : 2026/11/21
@Desc  : 商品敏感资料独立查询和修改接口
"""

from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.services import build_audit_context
from apps.products.api.serializers import (
    ProductSensitiveInfoSerializer,
    ProductSensitiveInfoUpdateSerializer,
)
from apps.products.exceptions import ProductManageError
from apps.products.models import Product, ProductSensitiveInfo
from apps.rbac.permissions import HasRBACPermission
from common.api.responses import CustomResponse


class ProductSensitiveInfoView(APIView):
    """独立授权读取和修改商品敏感资料。"""

    permission_classes = [IsAuthenticated, HasRBACPermission]
    permission_map = {
        "GET": "products.view_sensitive",
        "PATCH": "products.update_sensitive",
    }
    audit_target_type = "product"
    audit_target_kwarg = "product_id"

    def get(self, request, product_id):
        """返回敏感资料；尚未创建时返回稳定空值。"""
        product = get_object_or_404(Product, pk=product_id)
        sensitive_info = _get_sensitive_info_or_empty(product)

        return CustomResponse(
            data=ProductSensitiveInfoSerializer(sensitive_info).data,
            message="获取商品敏感资料成功。",
            status=status.HTTP_200_OK,
        )

    def patch(self, request, product_id):
        """局部修改敏感资料，修改权限可以读取修改后的结果。"""
        product = get_object_or_404(Product, pk=product_id)
        current_sensitive_info = ProductSensitiveInfo.objects.filter(
            product=product,
        ).first()
        serializer = ProductSensitiveInfoUpdateSerializer(
            data=request.data,
            context={"sensitive_info": current_sensitive_info},
        )
        serializer.is_valid(raise_exception=True)

        try:
            sensitive_info = serializer.save(
                product_id=product.pk,
                operator=request.user,
                audit_context=build_audit_context(request),
            )
        except ProductManageError as exc:
            raise ValidationError(
                {
                    "code": exc.code,
                    "message": exc.message,
                    **exc.details,
                }
            ) from exc

        return CustomResponse(
            data=ProductSensitiveInfoSerializer(sensitive_info).data,
            message="商品敏感资料修改成功。",
            status=status.HTTP_200_OK,
        )


def _get_sensitive_info_or_empty(product):
    """读取不产生数据库写入，无记录时使用空模型生成稳定结构。"""
    try:
        return product.sensitive_info
    except ProductSensitiveInfo.DoesNotExist:
        return ProductSensitiveInfo(product=product)
