"""
-*- coding: utf-8 -*-
@File  : stock.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 检查仓库及库存明细查询并整理返回字段
"""

from rest_framework import serializers

from apps.inventory.models import InventoryStockRecord, InventoryStockSnapshot, InventoryStockSource


class StockSourceQuerySerializer(serializers.Serializer):
    provider_id = serializers.IntegerField(min_value=1, required=False)
    site_id = serializers.IntegerField(min_value=1, required=False)


class StockRecordQuerySerializer(serializers.Serializer):
    snapshot_id = serializers.IntegerField(min_value=1, required=False)
    keyword = serializers.CharField(max_length=200, required=False, allow_blank=True)
    availability = serializers.ChoiceField(
        choices=("positive", "zero", "negative", "unknown"), required=False,
    )


class StockSourceSerializer(serializers.ModelSerializer):
    provider_id = serializers.IntegerField(source="connection.provider_id")

    class Meta:
        model = InventoryStockSource
        fields = ("id", "provider_id", "site_id", "warehouse_code", "external_site_code")


class StockSnapshotSerializer(serializers.ModelSerializer):
    class Meta:
        model = InventoryStockSnapshot
        fields = ("id", "fetched_at")


class StockRecordSerializer(serializers.ModelSerializer):
    class Meta:
        model = InventoryStockRecord
        fields = (
            "id", "position", "external_sku", "external_site_code",
            "total", "available", "waiting_for_shelf", "preparing", "transferring",
        )
