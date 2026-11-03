"""
-*- coding: utf-8 -*-
@File  : user_manage.py
@Author: 61ackPink
@Time  : 2026/10/26
@Desc  : 用户管理列表参数和用户信息
"""

from rest_framework import serializers

from apps.users.api.serializers.user import UserInfoSerializer
from apps.users.models import User


class UserManageQuerySerializer(serializers.Serializer):
    """检查用户列表查询参数。"""

    status = serializers.ChoiceField(
        choices=User.Status.choices,
        required=False,
    )
    keyword = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True,
        trim_whitespace=True,
    )


class UserManageInfoSerializer(UserInfoSerializer):
    """用户管理列表显示的信息。"""

    reviewed_by_name = serializers.SerializerMethodField()

    status_label = serializers.CharField(
        source="get_status_display",
        read_only=True,
    )
    last_login = serializers.DateTimeField(
        read_only=True,
        allow_null=True,
    )
    created_at = serializers.DateTimeField(
        read_only=True,
    )
    updated_at = serializers.DateTimeField(
        read_only=True,
    )
    reviewed_at = serializers.DateTimeField(
        read_only=True,
        allow_null=True,
    )
    reviewed_by_id = serializers.IntegerField(
        read_only=True,
        allow_null=True,
    )
    review_reason = serializers.CharField(
        read_only=True,
    )
    role_name = serializers.CharField(
        source="role.name",
        read_only=True,
        allow_null=True,
    )
    role_code = serializers.CharField(
        source="role.code",
        read_only=True,
        allow_null=True,
    )

    def get_reviewed_by_name(self, obj):
        """审核人优先显示昵称，没有昵称就显示用户名。"""
        if not obj.reviewed_by:
            return None

        return obj.reviewed_by.nickname or obj.reviewed_by.username


class UserManageUpdateSerializer(serializers.Serializer):
    """检查用户修改参数。"""

    status = serializers.ChoiceField(
        choices=[
            (User.Status.ACTIVE, "正常"),
            (User.Status.DISABLED, "已停用"),
        ],
        required=False,
    )
    role_id = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=1,
    )

    def validate(self, attrs):
        """至少填写一个要修改的字段。"""
        if not attrs:
            raise serializers.ValidationError(
                "请填写要修改的内容。"
            )

        return attrs
