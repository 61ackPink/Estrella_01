"""
-*- coding: utf-8 -*-
@File  : permission.py
@Author: 61ackPink
@Time  : 2026/11/03
@Desc  : 操作权限列表参数和权限信息
"""

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from apps.rbac.exceptions import PermissionManageError
from apps.rbac.models import Permission
from apps.rbac.services import (
    create_permission,
    update_permission,
)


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


class PermissionCreateSerializer(serializers.Serializer):
    """检查创建操作权限参数。"""

    name = serializers.CharField(
        max_length=50,
    )
    code = serializers.CharField(
        max_length=100,
    )
    page_id = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=1,
    )
    description = serializers.CharField(
        required=False,
        allow_blank=True,
        default="",
    )
    is_active = serializers.BooleanField(
        required=False,
        default=True,
    )

    def validate_name(self, value):
        """清理权限名称。"""
        return value.strip()

    def validate_code(self, value):
        """检查权限编码格式和重复情况。"""
        value = value.strip().lower()

        try:
            Permission.code_validator(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(
                exc.messages
            ) from exc

        if Permission.objects.filter(
            code__iexact=value,
        ).exists():
            raise serializers.ValidationError(
                "这个权限编码已经被使用。"
            )

        return value

    def create(self, validated_data):
        """调用权限服务创建操作权限。"""
        try:
            return create_permission(
                **validated_data,
            )
        except PermissionManageError as exc:
            raise serializers.ValidationError(
                {
                    "code": exc.code,
                    "message": exc.message,
                }
            ) from exc
        except DjangoValidationError as exc:
            if hasattr(exc, "message_dict"):
                raise serializers.ValidationError(
                    exc.message_dict
                ) from exc

            raise serializers.ValidationError(
                {
                    "non_field_errors": exc.messages,
                }
            ) from exc


class PermissionUpdateSerializer(serializers.Serializer):
    """检查修改操作权限参数。"""

    name = serializers.CharField(
        max_length=50,
        required=False,
    )
    code = serializers.CharField(
        max_length=100,
        required=False,
    )
    page_id = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=1,
    )
    description = serializers.CharField(
        required=False,
        allow_blank=True,
    )
    is_active = serializers.BooleanField(
        required=False,
    )

    def validate_name(self, value):
        """清理权限名称。"""
        return value.strip()

    def validate_code(self, value):
        """检查权限编码格式和重复情况。"""
        value = value.strip().lower()

        try:
            Permission.code_validator(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(
                exc.messages
            ) from exc

        code_exists = Permission.objects.filter(
            code__iexact=value,
        ).exclude(
            pk=self.instance.pk,
        ).exists()

        if code_exists:
            raise serializers.ValidationError(
                "这个权限编码已经被使用。"
            )

        return value

    def validate(self, attrs):
        """至少填写一个要修改的字段。"""
        if not attrs:
            raise serializers.ValidationError(
                "请填写要修改的操作权限信息。"
            )

        return attrs

    def update(self, instance, validated_data):
        """调用权限服务修改操作权限。"""
        try:
            return update_permission(
                permission_id=instance.pk,
                **validated_data,
            )
        except PermissionManageError as exc:
            raise serializers.ValidationError(
                {
                    "code": exc.code,
                    "message": exc.message,
                }
            ) from exc
        except DjangoValidationError as exc:
            if hasattr(exc, "message_dict"):
                raise serializers.ValidationError(
                    exc.message_dict
                ) from exc

            raise serializers.ValidationError(
                {
                    "non_field_errors": exc.messages,
                }
            ) from exc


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
