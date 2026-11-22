"""
-*- coding: utf-8 -*-
@File  : product_attachment.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品附件创建修改参数与安全返回结构
"""

from urllib.parse import urlsplit

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from apps.products.exceptions import ProductAttachmentManageError
from apps.products.models import ProductAttachment
from apps.products.services import (
    create_product_external_attachment,
    create_product_file_attachment,
    update_product_attachment_info,
)


class ProductAttachmentInfoSerializer(serializers.Serializer):
    """返回附件元数据，不暴露对象键、外链或访问地址。"""

    id = serializers.IntegerField(read_only=True)
    product_id = serializers.IntegerField(read_only=True)
    source_type = serializers.CharField(read_only=True)
    source_type_label = serializers.CharField(
        source="get_source_type_display",
        read_only=True,
    )
    attachment_type = serializers.CharField(read_only=True)
    attachment_type_label = serializers.CharField(
        source="get_attachment_type_display",
        read_only=True,
    )
    name = serializers.CharField(read_only=True)
    original_filename = serializers.CharField(read_only=True)
    mime_type = serializers.CharField(read_only=True)
    file_size = serializers.IntegerField(
        read_only=True,
        allow_null=True,
    )
    notes = serializers.CharField(read_only=True)
    created_by_id = serializers.IntegerField(
        read_only=True,
        allow_null=True,
    )
    created_by_username = serializers.CharField(
        source="created_by.username",
        read_only=True,
        allow_null=True,
    )
    created_by_nickname = serializers.CharField(
        source="created_by.nickname",
        read_only=True,
        allow_null=True,
    )
    updated_by_id = serializers.IntegerField(
        read_only=True,
        allow_null=True,
    )
    updated_by_username = serializers.CharField(
        source="updated_by.username",
        read_only=True,
        allow_null=True,
    )
    updated_by_nickname = serializers.CharField(
        source="updated_by.nickname",
        read_only=True,
        allow_null=True,
    )
    created_at = serializers.DateTimeField(read_only=True)
    updated_at = serializers.DateTimeField(read_only=True)


class ProductAttachmentCreateSerializer(serializers.Serializer):
    """检查实际文件或外部链接附件创建参数。"""

    source_type = serializers.ChoiceField(
        choices=ProductAttachment.SourceType.choices,
    )
    attachment_type = serializers.ChoiceField(
        choices=ProductAttachment.AttachmentType.choices,
        default=ProductAttachment.AttachmentType.OTHER,
    )
    name = serializers.CharField(
        max_length=255,
        trim_whitespace=True,
    )
    notes = serializers.CharField(
        required=False,
        allow_blank=True,
        trim_whitespace=True,
    )
    file = serializers.FileField(required=False)
    external_url = serializers.URLField(
        max_length=1000,
        required=False,
        allow_blank=True,
        trim_whitespace=True,
    )

    def validate_external_url(self, value):
        """外部附件地址只允许 HTTP/HTTPS。"""
        if value and urlsplit(value).scheme.lower() not in {"http", "https"}:
            raise serializers.ValidationError(
                "外部链接只支持 HTTP/HTTPS 地址。"
            )

        return value

    def validate(self, attrs):
        """拒绝额外字段并保证两种附件来源严格二选一。"""
        supported_fields = set(self.fields)
        unknown_fields = set(self.initial_data) - supported_fields
        if unknown_fields:
            raise serializers.ValidationError(
                {
                    field: "商品附件创建接口不支持这个字段。"
                    for field in sorted(unknown_fields)
                }
            )

        source_type = attrs["source_type"]
        uploaded_file = attrs.get("file")
        external_url = attrs.get("external_url", "")
        errors = {}

        if source_type == ProductAttachment.SourceType.FILE:
            if uploaded_file is None:
                errors["file"] = "实际文件附件必须上传文件。"
            if external_url:
                errors["external_url"] = (
                    "实际文件附件不能同时填写外部链接。"
                )
        else:
            if uploaded_file is not None:
                errors["file"] = "外部链接附件不能同时上传文件。"
            if not external_url:
                errors["external_url"] = (
                    "外部链接附件必须填写外部链接。"
                )

        if errors:
            raise serializers.ValidationError(errors)

        return attrs

    def create(self, validated_data):
        """按来源调用对应创建服务，并转换稳定业务错误。"""
        common_data = {
            "product_id": self.context["product_id"],
            "attachment_type": validated_data["attachment_type"],
            "name": validated_data["name"],
            "notes": validated_data.get("notes", ""),
            "operator": self.context["request"].user,
            "audit_context": self.context.get("audit_context"),
        }

        try:
            if (
                validated_data["source_type"]
                == ProductAttachment.SourceType.FILE
            ):
                return create_product_file_attachment(
                    uploaded_file=validated_data["file"],
                    **common_data,
                )

            return create_product_external_attachment(
                external_url=validated_data["external_url"],
                **common_data,
            )
        except ProductAttachmentManageError as exc:
            raise serializers.ValidationError(
                {
                    "code": exc.code,
                    "message": exc.message,
                    **exc.details,
                }
            ) from exc
        except DjangoValidationError as exc:
            if hasattr(exc, "message_dict"):
                raise serializers.ValidationError(
                    exc.message_dict
                ) from exc

            raise serializers.ValidationError(
                {"non_field_errors": exc.messages}
            ) from exc


class ProductAttachmentUpdateSerializer(serializers.Serializer):
    """检查商品附件展示信息局部修改参数。"""

    attachment_type = serializers.ChoiceField(
        choices=ProductAttachment.AttachmentType.choices,
        required=False,
    )
    name = serializers.CharField(
        max_length=255,
        required=False,
        trim_whitespace=True,
    )
    notes = serializers.CharField(
        required=False,
        allow_blank=True,
        trim_whitespace=True,
    )

    def validate(self, attrs):
        """拒绝空修改和来源、文件定位等额外字段。"""
        supported_fields = set(self.fields)
        unknown_fields = set(self.initial_data) - supported_fields
        if unknown_fields:
            raise serializers.ValidationError(
                {
                    field: "商品附件修改接口不支持这个字段。"
                    for field in sorted(unknown_fields)
                }
            )

        if not attrs:
            raise serializers.ValidationError(
                "请填写要修改的商品附件信息。"
            )

        return attrs

    def update(self, instance, validated_data):
        """调用服务原子修改附件展示信息。"""
        try:
            return update_product_attachment_info(
                product_id=instance.product_id,
                attachment_id=instance.pk,
                operator=self.context["request"].user,
                audit_context=self.context.get("audit_context"),
                **validated_data,
            )
        except ProductAttachmentManageError as exc:
            raise serializers.ValidationError(
                {
                    "code": exc.code,
                    "message": exc.message,
                    **exc.details,
                }
            ) from exc
        except DjangoValidationError as exc:
            if hasattr(exc, "message_dict"):
                raise serializers.ValidationError(
                    exc.message_dict
                ) from exc

            raise serializers.ValidationError(
                {"non_field_errors": exc.messages}
            ) from exc
