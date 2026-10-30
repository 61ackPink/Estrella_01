"""
-*- coding: utf-8 -*-
@File  : register.py
@Author: 61ackPink
@Time  : 2026/10/22
@Desc  : 用户注册序列化器
"""

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from apps.users.models import User
from apps.users.services import create_user


class UserRegisterSerializer(serializers.Serializer):
    """用户注册序列化器。"""

    id = serializers.IntegerField(read_only=True)
    username = serializers.CharField(
        max_length=20,
    )
    nickname = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True,
    )
    email = serializers.EmailField(
        required=False,
        allow_blank=True,
        allow_null=True,
    )
    password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        style={"input_type": "password"},
    )
    password_confirm = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        style={"input_type": "password"},
    )
    status = serializers.CharField(
        read_only=True,
    )

    def validate(self, attrs):
        """检查两次输入的密码是否一致。"""
        if attrs["password"] != attrs["password_confirm"]:
            raise serializers.ValidationError(
                {
                    "password_confirm": "两次输入的密码不一致。",
                }
            )

        return attrs

    def create(self, validated_data):
        """调用用户服务创建用户。"""
        validated_data.pop("password_confirm")

        try:
            return create_user(**validated_data)
        except DjangoValidationError as exc:
            if hasattr(exc, "message_dict"):
                raise serializers.ValidationError(
                    exc.message_dict
                ) from exc

            raise serializers.ValidationError(
                {
                    "non_field_errors": exc.messages,
                }
            ) from exc

    def validate_username(self, value):
        """检查用户名有没有被使用。"""
        value = value.strip()

        if User.objects.filter(
                username__iexact=value,
        ).exists():
            raise serializers.ValidationError(
                "这个用户名已经被使用。"
            )

        return value

    def validate_email(self, value):
        """检查邮箱有没有被使用。"""
        if not value:
            return None

        value = value.strip().lower()

        if User.objects.filter(
                email__iexact=value,
        ).exists():
            raise serializers.ValidationError(
                "这个邮箱已经被使用。"
            )

        return value
