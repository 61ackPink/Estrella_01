"""
-*- coding: utf-8 -*-
@File  : permission.py
@Author: 61ackPink
@Time  : 2026/11/03
@Desc  : 操作权限列表参数和权限信息
"""

from rest_framework import serializers


class PermissionQuerySerializer(serializers.Serializer):
    """检查操作权限列表查询参数。"""

    keyword = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True,
        trim_whitespace=True,
    )
    page_id = serializers.IntegerField(
        required=False,
        min_value=1,
    )
    is_active = serializers.BooleanField(
        required=False,
        allow_null=True,
        default=None,
    )


class PermissionInfoSerializer(serializers.Serializer):
    """操作权限列表显示的信息。"""

    id = serializers.IntegerField(read_only=True)
    name = serializers.CharField(read_only=True)
    code = serializers.CharField(read_only=True)
    page_id = serializers.IntegerField(
        read_only=True,
        allow_null=True,
    )
    page_name = serializers.CharField(
        source="page.name",
        read_only=True,
        allow_null=True,
    )
    description = serializers.CharField(read_only=True)
    is_system = serializers.BooleanField(read_only=True)
    is_active = serializers.BooleanField(read_only=True)
    role_count = serializers.IntegerField(read_only=True)
    created_at = serializers.DateTimeField(read_only=True)
    updated_at = serializers.DateTimeField(read_only=True)
