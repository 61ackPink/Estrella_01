"""
-*- coding: utf-8 -*-
@File  : role.py
@Author: 61ackPink
@Time  : 2026/11/03
@Desc  : 角色列表参数和角色信息
"""

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from apps.rbac.exceptions import RoleManageError
from apps.rbac.models import Role
from apps.rbac.services import (
    create_role,
    update_role,
)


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
        allow_null=True,
        default=None,
    )


class RoleCreateSerializer(serializers.Serializer):
    """检查创建角色参数。"""

    id = serializers.IntegerField(read_only=True)
    name = serializers.CharField(
        max_length=50,
    )
    code = serializers.CharField(
        max_length=50,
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
        """检查角色名称有没有被使用。"""
        value = value.strip()

        if Role.objects.filter(
                name__iexact=value,
        ).exists():
            raise serializers.ValidationError(
                "这个角色名称已经被使用。"
            )

        return value

    def validate_code(self, value):
        """检查角色编码格式和重复情况。"""
        value = value.strip().lower()

        try:
            Role.code_validator(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(
                exc.messages
            ) from exc

        if Role.objects.filter(
                code__iexact=value,
        ).exists():
            raise serializers.ValidationError(
                "这个角色编码已经被使用。"
            )

        return value

    def create(self, validated_data):
        """调用角色服务创建角色。"""
        try:
            return create_role(**validated_data)
        except RoleManageError as exc:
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


class RoleUpdateSerializer(serializers.Serializer):
    """检查修改角色参数。"""

    name = serializers.CharField(
        max_length=50,
        required=False,
    )
    code = serializers.CharField(
        max_length=50,
        required=False,
    )
    description = serializers.CharField(
        required=False,
        allow_blank=True,
    )
    is_active = serializers.BooleanField(
        required=False,
    )

    def validate_name(self, value):
        """检查角色名称有没有被其他角色使用。"""
        value = value.strip()

        name_exists = Role.objects.filter(
            name__iexact=value,
        ).exclude(
            pk=self.instance.pk,
        ).exists()

        if name_exists:
            raise serializers.ValidationError(
                "这个角色名称已经被使用。"
            )

        return value

    def validate_code(self, value):
        """检查角色编码格式和重复情况。"""
        value = value.strip().lower()

        try:
            Role.code_validator(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(
                exc.messages
            ) from exc

        code_exists = Role.objects.filter(
            code__iexact=value,
        ).exclude(
            pk=self.instance.pk,
        ).exists()

        if code_exists:
            raise serializers.ValidationError(
                "这个角色编码已经被使用。"
            )

        return value

    def validate(self, attrs):
        """至少填写一个要修改的字段。"""
        if not attrs:
            raise serializers.ValidationError(
                "请填写要修改的角色信息。"
            )

        return attrs

    def update(self, instance, validated_data):
        """调用角色服务修改角色。"""
        try:
            return update_role(
                role_id=instance.pk,
                **validated_data,
            )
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
