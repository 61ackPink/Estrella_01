"""
-*- coding: utf-8 -*-
@File  : stock_export.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 校验库存 Excel 导出范围和列编码
"""

from rest_framework import serializers

from apps.inventory.api.serializers.stock import StockRecordQuerySerializer
from apps.inventory.services.stock_detail_export import (
    EXPORT_COLUMNS_BY_CODE as DETAIL_COLUMNS,
    MAX_EXPORT_RECORDS,
)
from apps.inventory.services.summary_dataset import MAX_PRODUCTS
from apps.inventory.services.summary_export import EXPORT_COLUMNS_BY_CODE as SUMMARY_COLUMNS


class UniqueExportListField(serializers.ListField):
    default_error_messages = {"duplicate": "列表中不能有重复项。"}

    def to_internal_value(self, data):
        values = super().to_internal_value(data)
        if len(values) != len(set(values)):
            self.fail("duplicate")
        return values


def reject_unknown_export_parameters(serializer):
    unknown = set(serializer.initial_data) - serializer.fields.keys()
    if unknown:
        raise serializers.ValidationError({
            field: ["该字段不支持导出。"] for field in sorted(unknown)
        })


class StockDetailExportSerializer(StockRecordQuerySerializer):
    snapshot_id = serializers.IntegerField(min_value=1)
    record_ids = UniqueExportListField(
        child=serializers.IntegerField(min_value=1), required=False, allow_empty=False,
        max_length=MAX_EXPORT_RECORDS,
    )
    fields = UniqueExportListField(
        child=serializers.ChoiceField(choices=tuple(DETAIL_COLUMNS)), required=False, allow_empty=False,
        max_length=len(DETAIL_COLUMNS),
    )

    def validate(self, attrs):
        reject_unknown_export_parameters(self)
        return super().validate(attrs)


class StockSummaryExportSerializer(serializers.Serializer):
    product_ids = UniqueExportListField(
        child=serializers.IntegerField(min_value=1), required=False, allow_empty=False,
        max_length=MAX_PRODUCTS,
    )
    fields = UniqueExportListField(
        child=serializers.ChoiceField(choices=tuple(SUMMARY_COLUMNS)), required=False, allow_empty=False,
        max_length=len(SUMMARY_COLUMNS),
    )

    def validate(self, attrs):
        reject_unknown_export_parameters(self)
        return attrs
