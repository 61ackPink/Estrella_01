"""
-*- coding: utf-8 -*-
@File  : user_access.py
@Author: 61ackPink
@Time  : 2026/11/05
@Desc  : 当前用户页面和操作权限
"""

from rest_framework import serializers

from apps.rbac.api.serializers.page import PageTreeSerializer


class UserAccessSerializer(serializers.Serializer):
    """当前用户的角色、页面和操作权限。"""

    is_root = serializers.BooleanField(read_only=True)
    role_id = serializers.IntegerField(
        read_only=True,
        allow_null=True,
    )
    role_name = serializers.CharField(
        read_only=True,
        allow_null=True,
    )
    role_code = serializers.CharField(
        read_only=True,
        allow_null=True,
    )
    role_is_active = serializers.BooleanField(
        read_only=True,
        allow_null=True,
    )
    pages = PageTreeSerializer(
        many=True,
        read_only=True,
    )
    permission_codes = serializers.ListField(
        child=serializers.CharField(),
        read_only=True,
    )
