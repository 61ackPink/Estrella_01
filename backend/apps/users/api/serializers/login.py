"""
-*- coding: utf-8 -*-
@File  : login.py
@Author: 61ackPink
@Time  : 2026/10/23
@Desc  : 用户登录序列化器
"""

from rest_framework import serializers

from apps.users.exceptions import UserLoginError
from apps.users.services import login_user


class LoginUserSerializer(serializers.Serializer):
    """登录成功后的用户信息。"""

    id = serializers.IntegerField(read_only=True)
    username = serializers.CharField(read_only=True)
    nickname = serializers.CharField(read_only=True)
    avatar = serializers.ImageField(read_only=True)
    email = serializers.EmailField(read_only=True)
    status = serializers.CharField(read_only=True)
    role_id = serializers.IntegerField(
        read_only=True,
        allow_null=True,
    )
    is_root = serializers.BooleanField(read_only=True)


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

    user = LoginUserSerializer(read_only=True)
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