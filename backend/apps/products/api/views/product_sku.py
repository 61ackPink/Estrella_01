"""
-*- coding: utf-8 -*-
@File  : product_sku.py
@Author: 61ackPink
@Time  : 2026/11/21
@Desc  : 商品 SKU 编号推荐接口
"""

from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.products.api.serializers import (
    ProductSkuSuggestionQuerySerializer,
)
from apps.products.exceptions import ProductManageError
from apps.products.services import suggest_product_sku
from apps.rbac.permissions import HasRBACPermission
from common.api.responses import CustomResponse


class ProductSkuSuggestionView(APIView):
    """根据已有商品编号提供不占号的 SKU 建议。"""

    permission_classes = [IsAuthenticated, HasRBACPermission]
    permission_map = {
        "GET": "products.create",
    }

    def get(self, request):
        """返回指定前缀下的下一个标准数字编号。"""
        query_serializer = ProductSkuSuggestionQuerySerializer(
            data=request.query_params,
        )
        query_serializer.is_valid(raise_exception=True)

        try:
            suggestion = suggest_product_sku(
                prefix=query_serializer.validated_data["prefix"],
            )
        except ProductManageError as exc:
            raise ValidationError(
                {
                    "code": exc.code,
                    "message": exc.message,
                }
            ) from exc

        return CustomResponse(
            data=suggestion,
            message="获取 SKU 推荐成功。",
            status=status.HTTP_200_OK,
        )
