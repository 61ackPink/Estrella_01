"""
-*- coding: utf-8 -*-
@File  : role.py
@Author: 61ackPink
@Time  : 2026/11/03
@Desc  : 角色列表参数和角色信息
"""

from rest_framework import serializers


class RoleQuerySerializer(serializers.Serializer):
    """检查角色列表查询参数。"""

    keyword = serializers.CharField(
        max_length=50,
        required=False,
        allow_blank=True,
        trim_whitespace=True,
    )
    is_active = serializers.BooleanField(
        required=False,
    )


class RoleInfoSerializer(serializers.Serializer):
    """角色列表显示的信息。"""

    id = serializers.IntegerField(read_only=True)
    name = serializers.CharField(read_only=True)
    code = serializers.CharField(read_only=True)
    description = serializers.CharField(read_only=True)
    is_system = serializers.BooleanField(read_only=True)
    is_active = serializers.BooleanField(read_only=True)
    user_count = serializers.IntegerField(read_only=True)
    created_at = serializers.DateTimeField(read_only=True)
    updated_at = serializers.DateTimeField(read_only=True)
