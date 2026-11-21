"""
-*- coding: utf-8 -*-
@File  : product_batch_delete.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品批量安全删除参数校验
"""

from rest_framework import serializers

from apps.products.services import delete_products_batch


class ProductBatchDeleteSerializer(serializers.Serializer):
    """校验一次最多一百个待删除商品。"""

    product_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        allow_empty=False,
        max_length=100,
    )

    def validate_product_ids(self, value):
        """同一批次不能重复删除同一个商品。"""
        if len(value) != len(set(value)):
            raise serializers.ValidationError("商品编号不能重复。")
        return value

    def validate(self, attrs):
        """批量删除接口只接收商品编号。"""
        unknown_fields = set(self.initial_data) - {"product_ids"}
        if unknown_fields:
            raise serializers.ValidationError(
                {
                    field: "商品批量删除接口不支持这个字段。"
                    for field in sorted(unknown_fields)
                }
            )
        return attrs

    def create(self, validated_data):
        """调用批量删除服务并返回逐项处理结果。"""
        return delete_products_batch(
            product_ids=validated_data["product_ids"],
            operator=validated_data["operator"],
            audit_context=validated_data["audit_context"],
        )
