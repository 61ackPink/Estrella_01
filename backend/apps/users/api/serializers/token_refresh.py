"""
-*- coding: utf-8 -*-
@File  : token_refresh.py
@Author: 61ackPink
@Time  : 2026/10/23
@Desc  : JWT Token刷新序列化器
"""

from rest_framework import serializers

from apps.users.exceptions import UserLoginError
from apps.users.services import refresh_access_token


class TokenRefreshSerializer(serializers.Serializer):
    """Refresh Token刷新序列化器。"""

    refresh_token = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
    )
    access_token = serializers.CharField(
        read_only=True,
    )

    def create(self, validated_data):
        """验证Refresh Token并签发新的Access Token。"""
        try:
            return refresh_access_token(**validated_data)
        except UserLoginError as exc:
            raise serializers.ValidationError(
                {
                    "code": exc.code,
                    "message": exc.message,
                }
            ) from exc