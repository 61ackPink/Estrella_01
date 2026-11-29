"""
-*- coding: utf-8 -*-
@File  : stock_source.py
@Author: 61ackPink
@Time  : 2026/11/29
@Desc  : 检查选仓和仓库配置参数，整理仓库字段
"""

from rest_framework import serializers

from apps.overseas_warehouse.api.serializers.base import ConfigurationWriteSerializer
from apps.overseas_warehouse.models import InventoryStockSource


class StockSourceQuerySerializer(serializers.Serializer):
    provider_id = serializers.IntegerField(min_value=1, required=False)
    site_id = serializers.IntegerField(min_value=1, required=False)


class StockNavigationQuerySerializer(StockSourceQuerySerializer):
    def validate(self, attrs):
        if "site_id" in attrs and "provider_id" not in attrs:
            raise serializers.ValidationError({"provider_id": ["选择站点前请先指定服务商。"]})
        return attrs


class StockSourceSerializer(serializers.ModelSerializer):
    provider_id = serializers.IntegerField(source="connection.provider_id")

    class Meta:
        model = InventoryStockSource
        fields = ("id", "provider_id", "site_id", "warehouse_code", "external_site_code")


class StockSourceSettingsSerializer(StockSourceSerializer):
    class Meta(StockSourceSerializer.Meta):
        fields = (
            *StockSourceSerializer.Meta.fields, "connection_id", "is_active", "created_at", "updated_at",
        )


class StockSourceSettingsQuerySerializer(serializers.Serializer):
    connection_id = serializers.IntegerField(min_value=1, required=False)
    provider_id = serializers.IntegerField(min_value=1, required=False)
    site_id = serializers.IntegerField(min_value=1, required=False)
    keyword = serializers.CharField(max_length=100, required=False, allow_blank=True)


class StockSourceBindingSerializer(ConfigurationWriteSerializer):
    site_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    external_site_code = serializers.CharField(max_length=100, required=False, allow_blank=True)


class StockSourceCreateSerializer(StockSourceBindingSerializer):
    connection_id = serializers.IntegerField(min_value=1)
    warehouse_code = serializers.CharField(max_length=100)
