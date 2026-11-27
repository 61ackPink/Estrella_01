"""
-*- coding: utf-8 -*-
@File  : stock_source.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 检查仓库来源配置的请求和返回字段
"""

from rest_framework import serializers

from apps.inventory.api.serializers.base import ConfigurationWriteSerializer
from apps.inventory.api.serializers.stock import StockSourceSerializer


class StockSourceSettingsSerializer(StockSourceSerializer):
    class Meta(StockSourceSerializer.Meta):
        fields = (
            *StockSourceSerializer.Meta.fields, "connection_id", "created_at", "updated_at",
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
