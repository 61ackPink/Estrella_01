"""
-*- coding: utf-8 -*-
@File  : product_excel.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品 Excel 预览与新增导入上传参数校验
"""

from rest_framework import serializers

from apps.products.services.product_excel_preview_service import (
    PRODUCT_EXCEL_MAX_FILE_SIZE,
)
from common.excel import ExcelFileError, validate_uploaded_excel_file


class ProductExcelPreviewUploadSerializer(serializers.Serializer):
    """检查商品 Excel 预览上传文件。"""

    file = serializers.FileField()

    def validate_file(self, value):
        """只接收不超过 5 MB 的非空 xlsx 文件。"""
        try:
            return validate_uploaded_excel_file(
                value,
                max_file_size=PRODUCT_EXCEL_MAX_FILE_SIZE,
            )
        except ExcelFileError as exc:
            messages = {
                "excel_extension_invalid": (
                    "只支持 .xlsx 格式的商品 Excel 文件。"
                ),
                "excel_empty_file": "商品 Excel 文件不能为空。",
                "excel_file_too_large": (
                    "商品 Excel 文件不能超过 5 MB。"
                ),
            }
            raise serializers.ValidationError(
                messages.get(exc.code, "商品 Excel 文件校验失败。")
            ) from exc


class ProductExcelCreateImportSerializer(
    ProductExcelPreviewUploadSerializer,
):
    """检查商品 Excel 新增导入文件和显式确认参数。"""

    confirm = serializers.BooleanField(required=True)

    def validate_confirm(self, value):
        """导入执行必须由调用方明确确认。"""
        if not value:
            raise serializers.ValidationError(
                "执行商品新增导入前必须明确确认。"
            )

        return value

    def validate(self, attrs):
        """拒绝本阶段未定义的额外导入控制参数。"""
        unknown_fields = set(self.initial_data) - set(self.fields)
        if unknown_fields:
            raise serializers.ValidationError(
                {
                    field: "商品 Excel 新增导入不支持这个参数。"
                    for field in sorted(unknown_fields)
                }
            )

        return attrs


class ProductExcelUpdateImportSerializer(
    ProductExcelCreateImportSerializer,
):
    """检查商品 Excel 更新导入文件和显式确认参数。"""

    def validate_confirm(self, value):
        """更新导入执行必须由调用方明确确认。"""
        if not value:
            raise serializers.ValidationError(
                "执行商品更新导入前必须明确确认。"
            )

        return value

    def validate(self, attrs):
        """拒绝本阶段未定义的额外更新控制参数。"""
        unknown_fields = set(self.initial_data) - set(self.fields)
        if unknown_fields:
            raise serializers.ValidationError(
                {
                    field: "商品 Excel 更新导入不支持这个参数。"
                    for field in sorted(unknown_fields)
                }
            )

        return attrs
