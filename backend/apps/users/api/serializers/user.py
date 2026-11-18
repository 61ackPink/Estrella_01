"""
-*- coding: utf-8 -*-
@File  : user.py
@Author: 61ackPink
@Time  : 2026/10/23
@Desc  : 用户信息序列化器
"""

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from apps.users.models import User
from apps.users.services import update_user_profile
from common.storage import (
    UploadedImageValidationError,
    validate_uploaded_image,
)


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


class UserUpdateSerializer(serializers.Serializer):
    """修改用户资料。"""

    nickname = serializers.CharField(
        max_length=100,
        required=False,
    )
    email = serializers.EmailField(
        required=False,
        allow_blank=True,
        allow_null=True,
    )
    avatar = serializers.ImageField(
        required=False,
        allow_null=True,
    )

    def validate_nickname(self, value):
        """昵称不能只填写空格。"""
        value = value.strip()

        if not value:
            raise serializers.ValidationError(
                "昵称不能为空。"
            )

        return value

    def validate_email(self, value):
        """邮箱不能被其他用户使用。"""
        if not value:
            return None

        value = value.strip().lower()
        current_user = self.context["request"].user

        email_exists = User.objects.filter(
            email=value,
        ).exclude(
            pk=current_user.pk,
        ).exists()

        if email_exists:
            raise serializers.ValidationError(
                "这个邮箱已经被使用。"
            )

        return value

    def validate_avatar(self, value):
        """头像必须是大小和尺寸都符合要求的真实图片。"""
        if value is None:
            return value

        try:
            image_metadata = validate_uploaded_image(
                value,
                max_size=2 * 1024 * 1024,
                max_width=4096,
                max_height=4096,
            )
        except UploadedImageValidationError as exc:
            raise serializers.ValidationError(
                str(exc)
            ) from exc

        # upload_to 只需要可信后缀，原始文件名不会进入对象键。
        value.name = f"avatar{image_metadata['extension']}"

        return value

    def validate(self, attrs):
        """至少填写一个要修改的字段。"""
        if not attrs:
            raise serializers.ValidationError(
                "请填写要修改的资料。"
            )

        return attrs

    def update(self, instance, validated_data):
        """保存修改后的用户资料。"""
        try:
            return update_user_profile(
                user=instance,
                audit_context=self.context.get("audit_context"),
                **validated_data,
            )
        except DjangoValidationError as exc:
            if hasattr(exc, "message_dict"):
                raise serializers.ValidationError(
                    exc.message_dict
                ) from exc

            raise serializers.ValidationError(
                {"non_field_errors": exc.messages}
            ) from exc
