"""
-*- coding: utf-8 -*-
@File  : login.py
@Author: 61ackPink
@Time  : 2026/10/23
@Desc  : 用户登录序列化器
"""

from rest_framework import serializers

from apps.users.api.serializers.user import UserInfoSerializer
from apps.users.exceptions import UserLoginError
from apps.users.services import login_user


class UserLoginSerializer(serializers.Serializer):
    """用户登录序列化器。"""

    username = serializers.CharField(
        max_length=20,
        write_only=True,
    )
    password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        style={
            "input_type": "password",
        },
    )

    user = UserInfoSerializer(read_only=True)
    access_token = serializers.CharField(read_only=True)
    refresh_token = serializers.CharField(read_only=True)

    def create(self, validated_data):
        """调用登录服务完成身份验证和Token签发。"""
        try:
            return login_user(**validated_data)
        except UserLoginError as exc:
            raise serializers.ValidationError(
                {
                    "code": exc.code,
                    "message": exc.message,
                }
            ) from exc