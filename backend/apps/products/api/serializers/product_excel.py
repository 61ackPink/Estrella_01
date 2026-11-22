"""
-*- coding: utf-8 -*-
@File  : product_excel.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品 Excel 预览上传参数校验
"""

from pathlib import Path

from rest_framework import serializers

from apps.products.services.product_excel_preview_service import (
    PRODUCT_EXCEL_MAX_FILE_SIZE,
)


class ProductExcelPreviewUploadSerializer(serializers.Serializer):
    """检查商品 Excel 预览上传文件。"""

    file = serializers.FileField()

    def validate_file(self, value):
        """只接收不超过 5 MB 的非空 xlsx 文件。"""
        suffix = Path(value.name).suffix.lower()
        if suffix != ".xlsx":
            raise serializers.ValidationError(
                "只支持 .xlsx 格式的商品 Excel 文件。"
            )

        if value.size <= 0:
            raise serializers.ValidationError("商品 Excel 文件不能为空。")

        if value.size > PRODUCT_EXCEL_MAX_FILE_SIZE:
            raise serializers.ValidationError(
                "商品 Excel 文件不能超过 5 MB。"
            )

        return value
