"""
-*- coding: utf-8 -*-
@File  : tag.py
@Author: 61ackPink
@Time  : 2026/11/20
@Desc  : 商品标签查询、写入和返回结构
"""

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from apps.products.exceptions import ProductTagManageError
from apps.products.models import ProductTag
from apps.products.services import create_product_tag, update_product_tag


class ProductTagQuerySerializer(serializers.Serializer):
    """检查商品标签列表查询参数。"""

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


class ProductTagCreateSerializer(serializers.Serializer):
    """检查创建商品标签参数。"""

    name = serializers.CharField(max_length=50)
    description = serializers.CharField(
        max_length=500,
        required=False,
        allow_blank=True,
        default="",
    )
    is_active = serializers.BooleanField(
        required=False,
        default=True,
    )

    def validate_name(self, value):
        """标签名称按不区分大小写检查重复。"""
        value = value.strip()

        if ProductTag.objects.filter(name__iexact=value).exists():
            raise serializers.ValidationError(
                "这个标签名称已经被使用。"
            )

        return value

    def create(self, validated_data):
        """调用标签服务创建数据。"""
        try:
            return create_product_tag(**validated_data)
        except ProductTagManageError as exc:
            raise serializers.ValidationError(
                {
                    "code": exc.code,
                    "message": exc.message,
                }
            ) from exc
        except DjangoValidationError as exc:
            raise _convert_django_validation_error(exc) from exc


class ProductTagUpdateSerializer(serializers.Serializer):
    """检查修改商品标签参数。"""

    name = serializers.CharField(
        max_length=50,
        required=False,
    )
    description = serializers.CharField(
        max_length=500,
        required=False,
        allow_blank=True,
    )
    is_active = serializers.BooleanField(required=False)

    def validate_name(self, value):
        """标签名称不能与其他标签重复。"""
        value = value.strip()

        if ProductTag.objects.exclude(
            pk=self.instance.pk,
        ).filter(name__iexact=value).exists():
            raise serializers.ValidationError(
                "这个标签名称已经被使用。"
            )

        return value

    def validate(self, attrs):
        """至少提交一个修改字段。"""
        if not attrs:
            raise serializers.ValidationError(
                "请填写要修改的标签信息。"
            )

        return attrs

    def update(self, instance, validated_data):
        """调用标签服务修改数据。"""
        try:
            return update_product_tag(
                tag_id=instance.pk,
                **validated_data,
            )
        except DjangoValidationError as exc:
            raise _convert_django_validation_error(exc) from exc


class ProductTagInfoSerializer(serializers.Serializer):
    """商品标签列表和详情返回结构。"""

    id = serializers.IntegerField(read_only=True)
    name = serializers.CharField(read_only=True)
    description = serializers.CharField(read_only=True)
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
