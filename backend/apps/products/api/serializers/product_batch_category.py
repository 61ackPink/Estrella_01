"""
-*- coding: utf-8 -*-
@File  : product_batch_category.py
@Author: 61ackPink
@Time  : 2026/11/21
@Desc  : 商品批量分类操作参数校验
"""

from rest_framework import serializers

from apps.products.exceptions import ProductManageError
from apps.products.services import (
    ProductCategoryBatchOperation,
    update_product_categories_batch,
)


class ProductBatchCategoryUpdateSerializer(serializers.Serializer):
    """校验一次最多一百个商品和一百个目标分类。"""

    product_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        allow_empty=False,
        max_length=100,
    )
    operation = serializers.ChoiceField(
        choices=(
            ProductCategoryBatchOperation.ADD,
            ProductCategoryBatchOperation.REMOVE,
        ),
    )
    category_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        allow_empty=False,
        max_length=100,
    )

    def validate_product_ids(self, value):
        """同一批次不能重复处理同一个商品。"""
        if len(value) != len(set(value)):
            raise serializers.ValidationError("商品编号不能重复。")
        return value

    def validate_category_ids(self, value):
        """同一批次不能重复选择同一个分类。"""
        if len(value) != len(set(value)):
            raise serializers.ValidationError("商品分类编号不能重复。")
        return value

    def validate(self, attrs):
        """批量分类接口只接收商品、操作和分类编号。"""
        allowed_fields = {"product_ids", "operation", "category_ids"}
        unknown_fields = set(self.initial_data) - allowed_fields
        if unknown_fields:
            raise serializers.ValidationError(
                {
                    field: "商品批量分类接口不支持这个字段。"
                    for field in sorted(unknown_fields)
                }
            )
        return attrs

    def create(self, validated_data):
        """调用批量服务并转换批次级分类选择错误。"""
        try:
            return update_product_categories_batch(
                product_ids=validated_data["product_ids"],
                operation=validated_data["operation"],
                category_ids=validated_data["category_ids"],
                operator=validated_data["operator"],
                audit_context=validated_data["audit_context"],
            )
        except ProductManageError as exc:
            raise serializers.ValidationError(
                {
                    "code": exc.code,
                    "message": exc.message,
                    **exc.details,
                }
            ) from exc
