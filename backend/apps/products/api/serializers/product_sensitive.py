"""
-*- coding: utf-8 -*-
@File  : product_sensitive.py
@Author: 61ackPink
@Time  : 2026/11/21
@Desc  : 商品敏感资料查询返回和修改参数校验
"""

from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from apps.products.models import ProductSensitiveInfo
from apps.products.services import update_product_sensitive_info


class ProductSensitiveInfoSerializer(serializers.Serializer):
    """返回独立授权的商品敏感资料。"""

    product_id = serializers.IntegerField(read_only=True)
    purchase_cost = serializers.DecimalField(
        max_digits=14,
        decimal_places=4,
        read_only=True,
        allow_null=True,
    )
    purchase_currency = serializers.CharField(read_only=True)
    reference_price = serializers.DecimalField(
        max_digits=14,
        decimal_places=4,
        read_only=True,
        allow_null=True,
    )
    reference_currency = serializers.CharField(read_only=True)
    purchase_url = serializers.CharField(read_only=True)
    contact_phone = serializers.CharField(read_only=True)
    purchase_notes = serializers.CharField(read_only=True)
    created_at = serializers.DateTimeField(read_only=True, allow_null=True)
    updated_at = serializers.DateTimeField(read_only=True, allow_null=True)


class ProductSensitiveInfoUpdateSerializer(serializers.Serializer):
    """检查商品敏感资料局部修改参数。"""

    purchase_cost = serializers.DecimalField(
        max_digits=14,
        decimal_places=4,
        min_value=Decimal("0.0001"),
        required=False,
        allow_null=True,
    )
    purchase_currency = serializers.CharField(
        max_length=3,
        required=False,
        allow_blank=True,
        trim_whitespace=True,
    )
    reference_price = serializers.DecimalField(
        max_digits=14,
        decimal_places=4,
        min_value=Decimal("0.0001"),
        required=False,
        allow_null=True,
    )
    reference_currency = serializers.CharField(
        max_length=3,
        required=False,
        allow_blank=True,
        trim_whitespace=True,
    )
    purchase_url = serializers.URLField(
        max_length=500,
        required=False,
        allow_blank=True,
        trim_whitespace=True,
    )
    contact_phone = serializers.CharField(
        max_length=50,
        required=False,
        allow_blank=True,
        trim_whitespace=True,
    )
    purchase_notes = serializers.CharField(
        required=False,
        allow_blank=True,
        trim_whitespace=True,
    )

    def validate_purchase_currency(self, value):
        """采购币种为空表示清除，非空时统一大写。"""
        return self._validate_currency(value)

    def validate_reference_currency(self, value):
        """售价币种为空表示清除，非空时统一大写。"""
        return self._validate_currency(value)

    def validate(self, attrs):
        """拒绝额外字段，并按修改后的最终结果校验金额币种配对。"""
        supported_fields = set(self.fields)
        unknown_fields = set(self.initial_data) - supported_fields
        if unknown_fields:
            raise serializers.ValidationError(
                {
                    field: "商品敏感资料接口不支持这个字段。"
                    for field in sorted(unknown_fields)
                }
            )

        if not attrs:
            raise serializers.ValidationError(
                "请填写要修改的商品敏感资料。"
            )

        current = self.context.get("sensitive_info")
        purchase_cost = attrs.get(
            "purchase_cost",
            getattr(current, "purchase_cost", None),
        )
        purchase_currency = attrs.get(
            "purchase_currency",
            getattr(current, "purchase_currency", ""),
        )
        reference_price = attrs.get(
            "reference_price",
            getattr(current, "reference_price", None),
        )
        reference_currency = attrs.get(
            "reference_currency",
            getattr(current, "reference_currency", ""),
        )
        errors = {}

        if (purchase_cost is None) != (not purchase_currency):
            errors["purchase_currency"] = (
                "采购成本和币种必须同时填写或同时清空。"
            )

        if (reference_price is None) != (not reference_currency):
            errors["reference_currency"] = (
                "参考售价和币种必须同时填写或同时清空。"
            )

        if errors:
            raise serializers.ValidationError(errors)

        return attrs

    def create(self, validated_data):
        """调用服务创建或修改敏感资料。"""
        try:
            return update_product_sensitive_info(**validated_data)
        except DjangoValidationError as exc:
            if hasattr(exc, "message_dict"):
                raise serializers.ValidationError(
                    exc.message_dict
                ) from exc

            raise serializers.ValidationError(
                {"non_field_errors": exc.messages}
            ) from exc

    @staticmethod
    def _validate_currency(value):
        """币种只能是空字符串或三个英文字母。"""
        value = (value or "").strip().upper()
        if value and (
            len(value) != 3
            or not value.isascii()
            or not value.isalpha()
        ):
            raise serializers.ValidationError(
                "币种必须是三个英文字母。"
            )

        return value
