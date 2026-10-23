"""
-*- coding: utf-8 -*-
@File  : user.py
@Author: 61ackPink
@Time  : 2026/10/23
@Desc  : 用户信息序列化器
"""

from rest_framework import serializers


class UserInfoSerializer(serializers.Serializer):
    """用户基础信息序列化器。"""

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