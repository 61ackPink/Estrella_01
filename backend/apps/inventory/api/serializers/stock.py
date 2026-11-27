"""
-*- coding: utf-8 -*-
@File  : stock.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 检查仓库及库存明细查询并整理返回字段
"""

from decimal import Decimal

from rest_framework import serializers

from apps.inventory.models import InventoryStockRecord, InventoryStockSnapshot, InventoryStockSource
from apps.inventory.services.stock_status import availability_status


class StockSourceQuerySerializer(serializers.Serializer):
    provider_id = serializers.IntegerField(min_value=1, required=False)
    site_id = serializers.IntegerField(min_value=1, required=False)


class StockStatusQuerySerializer(serializers.Serializer):
    low_stock_threshold = serializers.DecimalField(
        max_digits=30, decimal_places=8, min_value=Decimal("0.00000001"), required=False,
    )


class StockRecordQuerySerializer(StockStatusQuerySerializer):
    snapshot_id = serializers.IntegerField(min_value=1, required=False)
    keyword = serializers.CharField(max_length=200, required=False, allow_blank=True)
    availability = serializers.ChoiceField(
        choices=("positive", "zero", "negative", "unknown", "low"), required=False,
    )

    def validate(self, attrs):
        if attrs.get("availability") == "low" and "low_stock_threshold" not in attrs:
            raise serializers.ValidationError({"low_stock_threshold": ["筛选低库存时请提供阈值。"]})
        return attrs


class StockDetailExportSerializer(StockRecordQuerySerializer):
    snapshot_id = serializers.IntegerField(min_value=1)

    def validate(self, attrs):
        unknown = set(self.initial_data) - self.fields.keys()
        if unknown:
            raise serializers.ValidationError({
                field: ["该字段不支持导出。"] for field in sorted(unknown)
            })
        return super().validate(attrs)


class StockSourceSerializer(serializers.ModelSerializer):
    provider_id = serializers.IntegerField(source="connection.provider_id")

    class Meta:
        model = InventoryStockSource
        fields = ("id", "provider_id", "site_id", "warehouse_code", "external_site_code")


class StockSnapshotSerializer(serializers.ModelSerializer):
    class Meta:
        model = InventoryStockSnapshot
        fields = ("id", "fetched_at", "last_fallback_at", "last_fallback_code")


class StockRecordSerializer(serializers.ModelSerializer):
    availability_status = serializers.SerializerMethodField()

    def get_availability_status(self, record):
        return availability_status(record.available, self.context.get("low_stock_threshold"))

    class Meta:
        model = InventoryStockRecord
        fields = (
            "id", "position", "external_sku", "external_site_code",
            "total", "available", "waiting_for_shelf", "preparing", "transferring", "availability_status",
        )
