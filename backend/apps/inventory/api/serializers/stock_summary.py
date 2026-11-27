"""
-*- coding: utf-8 -*-
@File  : stock_summary.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 检查跨仓汇总查询并整理返回字段
"""

from rest_framework import serializers

from apps.inventory.api.serializers.stock import StockStatusQuerySerializer
from apps.inventory.services.stock_status import summary_availability_status


class StockSummaryQuerySerializer(StockStatusQuerySerializer):
    provider_id = serializers.IntegerField(min_value=1, required=False)
    site_id = serializers.IntegerField(min_value=1, required=False)
    keyword = serializers.CharField(max_length=200, required=False, allow_blank=True)


class StockSummaryDatasetCreateSerializer(StockSummaryQuerySerializer):
    availability_status = serializers.ChoiceField(
        choices=("available", "low_stock", "out_of_stock", "negative", "unknown"), required=False,
    )

    def validate(self, attrs):
        unknown = set(self.initial_data) - self.fields.keys()
        if unknown:
            raise serializers.ValidationError({
                name: ["该字段不是数据集筛选条件。"] for name in sorted(unknown)
            })
        if attrs.get("availability_status") == "low_stock" and "low_stock_threshold" not in attrs:
            raise serializers.ValidationError({"low_stock_threshold": ["筛选低库存时请提供阈值。"]})
        return attrs


class StockSummaryDatasetInfoSerializer(serializers.Serializer):
    dataset_id = serializers.UUIDField(source="id")
    filters = serializers.DictField()
    created_at = serializers.DateTimeField()
    expires_at = serializers.DateTimeField()
    count = serializers.SerializerMethodField()

    def get_count(self, dataset):
        return len(dataset.rows)


class StockSummaryInfoSerializer(serializers.Serializer):
    product_id = serializers.IntegerField()
    product_sku = serializers.CharField(allow_null=True)
    product_name = serializers.CharField()
    product_status = serializers.CharField()
    data_status = serializers.CharField()
    totals = serializers.DictField()
    metric_source_counts = serializers.DictField()
    expected_source_count = serializers.IntegerField()
    matched_source_count = serializers.IntegerField()
    ambiguous_source_count = serializers.IntegerField()
    unconfigured_mapping_count = serializers.IntegerField()
    oldest_fetched_at = serializers.DateTimeField(allow_null=True)
    newest_fetched_at = serializers.DateTimeField(allow_null=True)
    fallback_source_count = serializers.IntegerField(allow_null=True, default=None)
    availability_status = serializers.SerializerMethodField()

    def get_availability_status(self, row):
        if "availability_status" in row:
            return row["availability_status"]
        return summary_availability_status(row, self.context.get("low_stock_threshold"))
