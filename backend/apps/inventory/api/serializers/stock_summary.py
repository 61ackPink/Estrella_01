"""
-*- coding: utf-8 -*-
@File  : stock_summary.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 检查跨仓汇总查询并整理返回字段
"""

from rest_framework import serializers


class StockSummaryQuerySerializer(serializers.Serializer):
    provider_id = serializers.IntegerField(min_value=1, required=False)
    site_id = serializers.IntegerField(min_value=1, required=False)
    keyword = serializers.CharField(max_length=200, required=False, allow_blank=True)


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
