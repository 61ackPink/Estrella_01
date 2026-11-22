"""
-*- coding: utf-8 -*-
@File  : product_excel_export.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品 Excel 导出范围与字段参数校验
"""

from rest_framework import serializers

from apps.products.api.serializers.product import ProductQuerySerializer
from apps.products.services.product_excel_export_service import (
    PRODUCT_EXCEL_EXPORT_FIELD_MAP,
    PRODUCT_EXCEL_EXPORT_MAX_ROWS,
    PRODUCT_EXCEL_EXPORT_SCOPES,
    PRODUCT_EXCEL_EXPORT_SCOPE_FILTERED,
    PRODUCT_EXCEL_EXPORT_SCOPE_SELECTED,
)


class ProductExcelExportSerializer(serializers.Serializer):
    """检查选中商品或当前筛选结果的导出参数。"""

    scope = serializers.ChoiceField(
        choices=PRODUCT_EXCEL_EXPORT_SCOPES,
    )
    product_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        allow_empty=False,
        max_length=PRODUCT_EXCEL_EXPORT_MAX_ROWS,
        required=False,
    )
    filters = ProductQuerySerializer(required=False)
    fields = serializers.ListField(
        child=serializers.ChoiceField(
            choices=tuple(PRODUCT_EXCEL_EXPORT_FIELD_MAP),
        ),
        allow_empty=False,
        required=False,
    )

    def validate_product_ids(self, value):
        """商品编号必须唯一，防止一条商品重复导出。"""
        if len(value) != len(set(value)):
            raise serializers.ValidationError("商品编号不能重复。")
        return value

    def validate_fields(self, value):
        """字段顺序由调用方决定，但字段不能重复。"""
        if len(value) != len(set(value)):
            raise serializers.ValidationError("商品导出字段不能重复。")
        return value

    def validate(self, attrs):
        """选中范围和筛选范围必须使用各自唯一的一组参数。"""
        unknown_fields = set(self.initial_data) - set(self.fields)
        if unknown_fields:
            raise serializers.ValidationError(
                {
                    field: "商品 Excel 导出不支持这个参数。"
                    for field in sorted(unknown_fields)
                }
            )

        raw_filters = self.initial_data.get("filters")
        if isinstance(raw_filters, dict):
            allowed_filters = set(self.fields["filters"].fields)
            unknown_filters = set(raw_filters) - allowed_filters
            if unknown_filters:
                raise serializers.ValidationError(
                    {
                        "filters": {
                            field: "商品筛选不支持这个参数。"
                            for field in sorted(unknown_filters)
                        }
                    }
                )

        scope = attrs["scope"]
        has_product_ids = "product_ids" in attrs
        has_filters = "filters" in attrs
        if scope == PRODUCT_EXCEL_EXPORT_SCOPE_SELECTED:
            if not has_product_ids:
                raise serializers.ValidationError(
                    {"product_ids": "按选中商品导出时必须填写商品编号。"}
                )
            if has_filters:
                raise serializers.ValidationError(
                    {"filters": "按选中商品导出时不能同时提交筛选条件。"}
                )

        if scope == PRODUCT_EXCEL_EXPORT_SCOPE_FILTERED and has_product_ids:
            raise serializers.ValidationError(
                {"product_ids": "按筛选结果导出时不能提交商品编号。"}
            )

        return attrs
