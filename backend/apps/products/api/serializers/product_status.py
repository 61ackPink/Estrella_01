"""
-*- coding: utf-8 -*-
@File  : product_status.py
@Author: 61ackPink
@Time  : 2026/11/21
@Desc  : 商品状态流转参数校验
"""

from rest_framework import serializers

from apps.products.models import Product
from apps.products.services import change_product_status


class ProductStatusUpdateSerializer(serializers.Serializer):
    """检查商品状态流转目标。"""

    status = serializers.ChoiceField(
        choices=(
            Product.Status.ACTIVE,
            Product.Status.DISABLED,
        ),
    )

    def validate(self, attrs):
        """状态接口只接受目标状态字段。"""
        unknown_fields = set(self.initial_data) - {"status"}
        if unknown_fields:
            raise serializers.ValidationError(
                {
                    field: "商品状态接口不支持这个字段。"
                    for field in sorted(unknown_fields)
                }
            )

        return attrs

    def update(self, instance, validated_data):
        """调用服务修改商品状态。"""
        return change_product_status(
            product_id=instance.pk,
            target_status=validated_data["status"],
            operator=validated_data["operator"],
            audit_context=validated_data.get("audit_context"),
        )
