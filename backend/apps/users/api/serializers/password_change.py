"""
-*- coding: utf-8 -*-
@File  : password_change.py
@Author: 61ackPink
@Time  : 2026/10/23
@Desc  : 用户修改密码序列化器
"""

from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from apps.users.exceptions import PasswordChangeError
from apps.users.services import change_password


class PasswordChangeSerializer(serializers.Serializer):
    """用户修改密码序列化器。"""

    old_password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
    )
    new_password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
    )
    confirm_password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
    )

    def validate(self, attrs):
        """检查两次新密码并执行Django密码规则。"""
        if attrs["new_password"] != attrs["confirm_password"]:
            raise serializers.ValidationError(
                {
                    "confirm_password": "两次输入的新密码不一致。",
                }
            )

        validate_password(
            attrs["new_password"],
            user=self.context["request"].user,
        )

        return attrs

    def create(self, validated_data):
        """调用密码服务完成密码修改。"""
        validated_data.pop("confirm_password")

        try:
            change_password(
                user=self.context["request"].user,
                audit_context=self.context.get("audit_context"),
                **validated_data,
            )
        except PasswordChangeError as exc:
            raise serializers.ValidationError(
                {
                    "code": exc.code,
                    "message": exc.message,
                }
            ) from exc

        return {}
