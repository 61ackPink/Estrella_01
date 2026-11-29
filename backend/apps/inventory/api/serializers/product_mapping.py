"""
-*- coding: utf-8 -*-
@File  : product_mapping.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 检查商品映射请求并整理返回字段
"""

from rest_framework import serializers

from apps.overseas_warehouse.api.serializers.base import ConfigurationWriteSerializer
from apps.inventory.models import InventoryProductMapping


class MappingInfoSerializer(serializers.ModelSerializer):
    product_sku = serializers.CharField(source="product.sku", allow_null=True, read_only=True)
    product_name = serializers.CharField(source="product.name_zh", read_only=True)

    class Meta:
        model = InventoryProductMapping
        fields = (
            "id", "site_id", "connection_id", "external_sku", "product_id",
            "product_sku", "product_name", "created_at", "updated_at",
        )


class MappingQuerySerializer(serializers.Serializer):
    site_id = serializers.IntegerField(min_value=1, required=False)
    keyword = serializers.CharField(max_length=200, required=False, allow_blank=True)


class MappingUpdateSerializer(ConfigurationWriteSerializer):
    product_id = serializers.IntegerField(min_value=1)


class MappingCreateSerializer(MappingUpdateSerializer):
    source_id = serializers.IntegerField(min_value=1)
    record_id = serializers.IntegerField(min_value=1)
