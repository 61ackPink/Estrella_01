"""
-*- coding: utf-8 -*-
@File  : product_detail.py
@Author: 61ackPink
@Time  : 2026/12/02
@Desc  : 校验库存行的 ERP 商品详情查询参数
"""

from rest_framework import serializers


class ProductDetailQuerySerializer(serializers.Serializer):
    """校验列表给出的客户 SKU，保留大小写和编码里的字符。"""

    customer_sku = serializers.CharField(max_length=255, trim_whitespace=False)

    def validate_customer_sku(self, value):
        """全是空格的 SKU 无法定位商品，正常 SKU 原样交给服务商。"""
        if not value.strip():
            raise serializers.ValidationError("请输入客户 SKU。")
        return value
