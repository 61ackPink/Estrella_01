"""
-*- coding: utf-8 -*-
@File  : product_sku.py
@Author: 61ackPink
@Time  : 2026/11/21
@Desc  : 商品 SKU 编号推荐查询参数
"""

from rest_framework import serializers


class ProductSkuSuggestionQuerySerializer(serializers.Serializer):
    """校验 SKU 推荐使用的标准前缀。"""

    prefix = serializers.RegexField(
        regex=r"^[A-Za-z0-9](?:[A-Za-z0-9_-]*[A-Za-z0-9])?$",
        max_length=90,
        trim_whitespace=True,
        error_messages={
            "blank": "请填写 SKU 前缀。",
            "invalid": (
                "SKU 前缀只能包含英文字母、数字、短横线和下划线，"
                "并且必须以字母或数字开头和结尾。"
            ),
            "max_length": "SKU 前缀不能超过 90 个字符。",
            "required": "请填写 SKU 前缀。",
        },
    )
