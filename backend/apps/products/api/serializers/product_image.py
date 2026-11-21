"""
-*- coding: utf-8 -*-
@File  : product_image.py
@Author: 61ackPink
@Time  : 2026/11/21
@Desc  : 商品图片关系整体替换参数校验
"""

from rest_framework import serializers

from apps.assets.models import ImageAsset
from apps.products.services import replace_product_images


class ProductImageReplaceSerializer(serializers.Serializer):
    """检查商品图片有序编号数组。"""

    image_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        allow_empty=True,
    )

    def validate_image_ids(self, value):
        """图片编号不能重复且必须来自现有公共图片资源。"""
        if len(value) != len(set(value)):
            raise serializers.ValidationError("商品图片不能重复选择。")

        if ImageAsset.objects.filter(pk__in=value).count() != len(value):
            raise serializers.ValidationError("图片资源不存在。")

        return value

    def validate(self, attrs):
        """整体替换接口只接受 image_ids。"""
        unknown_fields = set(self.initial_data) - {"image_ids"}
        if unknown_fields:
            raise serializers.ValidationError(
                {
                    field: "商品图片接口不支持这个字段。"
                    for field in sorted(unknown_fields)
                }
            )

        return attrs

    def update(self, instance, validated_data):
        """调用服务整体替换商品图片关系。"""
        return replace_product_images(
            product_id=instance.pk,
            **validated_data,
        )
