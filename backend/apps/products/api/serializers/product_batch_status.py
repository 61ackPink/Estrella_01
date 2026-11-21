"""
-*- coding: utf-8 -*-
@File  : product_batch_status.py
@Author: 61ackPink
@Time  : 2026/11/21
@Desc  : 商品批量状态操作参数校验
"""

from rest_framework import serializers

from apps.products.models import Product
from apps.products.services import change_product_status_batch


class ProductBatchStatusUpdateSerializer(serializers.Serializer):
    """校验一次最多一百个商品的目标状态。"""

    product_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        allow_empty=False,
        max_length=100,
    )
    status = serializers.ChoiceField(
        choices=(
            Product.Status.ACTIVE,
            Product.Status.DISABLED,
        ),
    )

    def validate_product_ids(self, value):
        """同一批次不能重复处理同一个商品。"""
        if len(value) != len(set(value)):
            raise serializers.ValidationError("商品编号不能重复。")
        return value

    def validate(self, attrs):
        """批量状态接口只接收商品编号和目标状态。"""
        unknown_fields = set(self.initial_data) - {"product_ids", "status"}
        if unknown_fields:
            raise serializers.ValidationError(
                {
                    field: "商品批量状态接口不支持这个字段。"
                    for field in sorted(unknown_fields)
                }
            )
        return attrs

    def create(self, validated_data):
        """调用批量服务并返回逐项处理结果。"""
        return change_product_status_batch(
            product_ids=validated_data["product_ids"],
            target_status=validated_data["status"],
            operator=validated_data["operator"],
            audit_context=validated_data["audit_context"],
        )
