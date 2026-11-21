"""
-*- coding: utf-8 -*-
@File  : category.py
@Author: 61ackPink
@Time  : 2026/11/20
@Desc  : 商品分类查询、写入和返回结构
"""

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from apps.products.exceptions import ProductCategoryManageError
from apps.products.models import ProductCategory
from apps.products.services import (
    create_product_category,
    update_product_category,
)


class ProductCategoryQuerySerializer(serializers.Serializer):
    """检查商品分类列表查询参数。"""

    keyword = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True,
        trim_whitespace=True,
    )
    is_active = serializers.BooleanField(
        required=False,
        allow_null=True,
        default=None,
    )


class ProductCategoryCreateSerializer(serializers.Serializer):
    """检查创建商品分类参数。"""

    name = serializers.CharField(max_length=100)
    description = serializers.CharField(
        max_length=500,
        required=False,
        allow_blank=True,
        default="",
    )
    sort_order = serializers.IntegerField(
        min_value=0,
        required=False,
        default=0,
    )
    is_active = serializers.BooleanField(
        required=False,
        default=True,
    )

    def validate_name(self, value):
        """分类名称按不区分大小写检查重复。"""
        value = value.strip()

        if ProductCategory.objects.filter(name__iexact=value).exists():
            raise serializers.ValidationError(
                "这个分类名称已经被使用。"
            )

        return value

    def create(self, validated_data):
        """调用分类服务创建数据。"""
        try:
            return create_product_category(**validated_data)
        except ProductCategoryManageError as exc:
            raise serializers.ValidationError(
                {
                    "code": exc.code,
                    "message": exc.message,
                }
            ) from exc
        except DjangoValidationError as exc:
            raise _convert_django_validation_error(exc) from exc


class ProductCategoryUpdateSerializer(serializers.Serializer):
    """检查修改商品分类参数。"""

    name = serializers.CharField(
        max_length=100,
        required=False,
    )
    description = serializers.CharField(
        max_length=500,
        required=False,
        allow_blank=True,
    )
    sort_order = serializers.IntegerField(
        min_value=0,
        required=False,
    )
    is_active = serializers.BooleanField(required=False)

    def validate_name(self, value):
        """分类名称不能与其他分类重复。"""
        value = value.strip()

        if ProductCategory.objects.exclude(
            pk=self.instance.pk,
        ).filter(name__iexact=value).exists():
            raise serializers.ValidationError(
                "这个分类名称已经被使用。"
            )

        return value

    def validate(self, attrs):
        """至少提交一个修改字段。"""
        if not attrs:
            raise serializers.ValidationError(
                "请填写要修改的分类信息。"
            )

        return attrs

    def update(self, instance, validated_data):
        """调用分类服务修改数据。"""
        try:
            return update_product_category(
                category_id=instance.pk,
                **validated_data,
            )
        except DjangoValidationError as exc:
            raise _convert_django_validation_error(exc) from exc


class ProductCategoryInfoSerializer(serializers.Serializer):
    """商品分类列表和详情返回结构。"""

    id = serializers.IntegerField(read_only=True)
    name = serializers.CharField(read_only=True)
    code = serializers.CharField(read_only=True, allow_null=True)
    description = serializers.CharField(read_only=True)
    sort_order = serializers.IntegerField(read_only=True)
    is_system = serializers.BooleanField(read_only=True)
    is_active = serializers.BooleanField(read_only=True)
    product_count = serializers.IntegerField(read_only=True)
    created_at = serializers.DateTimeField(read_only=True)
    updated_at = serializers.DateTimeField(read_only=True)


def _convert_django_validation_error(exc):
    """把模型校验转换为 DRF 字段错误。"""
    if hasattr(exc, "message_dict"):
        return serializers.ValidationError(exc.message_dict)

    return serializers.ValidationError(
        {"non_field_errors": exc.messages}
    )
