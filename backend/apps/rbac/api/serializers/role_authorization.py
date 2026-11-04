"""
-*- coding: utf-8 -*-
@File  : role_authorization.py
@Author: 61ackPink
@Time  : 2026/11/04
@Desc  : 角色授权信息
"""

from rest_framework import serializers


class RoleAuthorizationInfoSerializer(serializers.Serializer):
    """角色当前拥有的页面和操作权限。"""

    role_id = serializers.IntegerField(read_only=True)
    role_name = serializers.CharField(read_only=True)
    role_code = serializers.CharField(read_only=True)
    page_ids = serializers.ListField(
        child=serializers.IntegerField(),
        read_only=True,
    )
    permission_ids = serializers.ListField(
        child=serializers.IntegerField(),
        read_only=True,
    )


class RoleAuthorizationUpdateSerializer(serializers.Serializer):
    """检查角色授权参数。"""

    page_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        allow_empty=True,
    )
    permission_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        allow_empty=True,
    )

    def validate_page_ids(self, value):
        """页面编号不能重复。"""
        if len(value) != len(set(value)):
            raise serializers.ValidationError(
                "页面编号不能重复。"
            )

        return value

    def validate_permission_ids(self, value):
        """操作权限编号不能重复。"""
        if len(value) != len(set(value)):
            raise serializers.ValidationError(
                "操作权限编号不能重复。"
            )

        return value
