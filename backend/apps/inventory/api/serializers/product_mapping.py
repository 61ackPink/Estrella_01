"""
-*- coding: utf-8 -*-
@File  : product_mapping.py
@Author: 61ackPink
@Time : 2026/12/15 16:24
@Desc : 校验海外仓商品关联参数，返回关联及内部商品的公开信息
"""

from collections.abc import Mapping

from rest_framework import serializers
from rest_framework.settings import api_settings

from apps.inventory.api.serializers.stock import StockQuerySerializer
from common.api.pagination import StandardPageNumberPagination


class ProductMappingOptionQuerySerializer(StockQuerySerializer):
    """复用连接和仓库校验，增加商品搜索和分页参数。"""

    unknown_field_message = "商品选项查询只支持连接、仓库、关键词和分页参数。"
    keyword = serializers.CharField(max_length=100, allow_blank=True, required=False)
    page = serializers.IntegerField(min_value=1, required=False)
    page_size = serializers.IntegerField(
        min_value=1, max_value=StandardPageNumberPagination.max_page_size, required=False,
    )


class ProductMappingOptionSerializer(serializers.Serializer):
    """只返回关联选择框需要的商品信息。"""

    id = serializers.IntegerField(read_only=True)
    sku = serializers.CharField(read_only=True, allow_null=True)
    name_zh = serializers.CharField(read_only=True)
    is_mapped = serializers.BooleanField(read_only=True)


class ProductMappingUpdateSerializer(serializers.Serializer):
    """校验更换内部商品的参数，关联 ID 由路由提供。"""

    connection_id = serializers.IntegerField(min_value=1, max_value=2**63 - 1)
    warehouse_id = serializers.IntegerField(min_value=1, max_value=2**63 - 1)
    product_id = serializers.IntegerField(min_value=1, max_value=2**63 - 1)

    def to_internal_value(self, data):
        """只接受当前操作声明的字段，站点和操作人由后端确定。"""
        if isinstance(data, Mapping) and data.keys() - self.fields.keys():
            raise serializers.ValidationError({
                api_settings.NON_FIELD_ERRORS_KEY: ["请求包含不支持的字段。"],
            })

        return super().to_internal_value(data)


class ProductMappingCreateSerializer(ProductMappingUpdateSerializer):
    """建立关联时，除了连接、仓库和内部商品，还需要指定海外仓 SKU。"""

    product_sku = serializers.CharField(max_length=100)

    def to_internal_value(self, data):
        """要求前端按字符串传入 SKU，保留编码中的前导零。"""
        if isinstance(data, Mapping) and "product_sku" in data and not isinstance(data["product_sku"], str):
            raise serializers.ValidationError({
                "product_sku": ["海外仓商品 SKU 必须是字符串。"],
            })

        return super().to_internal_value(data)


class ProductMappingInfoSerializer(serializers.Serializer):
    """返回关联信息和内部商品主档中的 SKU、中文名称。"""

    # 海外仓商品关联信息。
    id = serializers.IntegerField(read_only=True)
    connection_id = serializers.IntegerField(read_only=True)
    site_code = serializers.CharField(read_only=True)
    product_sku = serializers.CharField(read_only=True)

    # 内部商品公开信息，不返回采购成本等敏感字段。
    product_id = serializers.IntegerField(read_only=True)
    internal_sku = serializers.CharField(source="product.sku", read_only=True, allow_null=True)
    product_name = serializers.CharField(source="product.name_zh", read_only=True)

    created_at = serializers.DateTimeField(read_only=True)
    updated_at = serializers.DateTimeField(read_only=True)
