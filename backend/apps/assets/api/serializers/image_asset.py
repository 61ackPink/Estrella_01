"""
-*- coding: utf-8 -*-
@File  : image_asset.py
@Author: 61ackPink
@Time  : 2026/11/23
@Desc  : 图片资源上传、查询和返回结构
"""

from pathlib import Path

from rest_framework import serializers

from apps.assets.api.fields import PublicImageUrlField
from apps.assets.constants import (
    IMAGE_ASSET_ALLOWED_FORMATS,
    IMAGE_ASSET_MAX_HEIGHT,
    IMAGE_ASSET_MAX_SIZE,
    IMAGE_ASSET_MAX_WIDTH,
    IMAGE_FORMAT_NAMES,
    IMAGE_MIME_TYPES,
)
from apps.assets.models import ImageAsset
from apps.assets.services import create_image_asset
from common.storage import (
    UploadedImageValidationError,
    validate_uploaded_image,
)


class ImageAssetQuerySerializer(serializers.Serializer):
    """检查图片资源列表查询参数。"""

    keyword = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True,
        trim_whitespace=True,
    )
    image_format = serializers.ChoiceField(
        choices=ImageAsset.Format.choices,
        required=False,
    )
    uploaded_by_id = serializers.IntegerField(
        required=False,
        min_value=1,
    )
    has_uploader = serializers.BooleanField(
        required=False,
        allow_null=True,
        # DRF 会把 QueryDict 中缺失的布尔字段当成 HTML 复选框未勾选，
        # 默认得到 false。这里显式使用 None，才能表示前端没有启用该筛选。
        default=None,
    )
    created_after = serializers.DateTimeField(
        required=False,
    )
    created_before = serializers.DateTimeField(
        required=False,
    )

    def validate(self, attrs):
        """检查时间范围和上传人筛选条件是否互相冲突。"""
        created_after = attrs.get("created_after")
        created_before = attrs.get("created_before")

        if (
            created_after
            and created_before
            and created_after > created_before
        ):
            raise serializers.ValidationError(
                {
                    "created_before": (
                        "结束时间不能早于开始时间。"
                    ),
                }
            )

        # 指定上传人 ID 代表图片必须仍有关联上传人，不能同时要求上传人为空。
        if (
            attrs.get("uploaded_by_id") is not None
            and attrs.get("has_uploader") is False
        ):
            raise serializers.ValidationError(
                {
                    "has_uploader": (
                        "指定上传人时，不能同时筛选无上传人的图片。"
                    ),
                }
            )

        return attrs


class ImageAssetUploaderQuerySerializer(serializers.Serializer):
    """检查图片上传人选项的查询参数。"""

    keyword = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True,
        trim_whitespace=True,
    )


class ImageAssetUploaderOptionSerializer(serializers.Serializer):
    """返回图片资源中实际出现过的上传人。"""

    id = serializers.IntegerField(read_only=True)
    username = serializers.CharField(read_only=True)
    nickname = serializers.CharField(read_only=True)
    display_name = serializers.SerializerMethodField()

    def get_display_name(self, obj):
        """优先显示昵称，历史空昵称数据回退到用户名。"""
        return obj.nickname or obj.username


class ImageAssetInfoSerializer(serializers.Serializer):
    """图片资源列表和详情显示的信息。"""

    id = serializers.IntegerField(read_only=True)
    # 对外只返回可访问 URL，不把数据库中的对象键和供应商配置暴露给前端。
    url = PublicImageUrlField(
        source="file",
        read_only=True,
    )
    thumbnail_url = PublicImageUrlField(
        source="thumbnail",
        read_only=True,
        allow_null=True,
    )
    original_filename = serializers.CharField(
        read_only=True,
    )
    image_format = serializers.CharField(read_only=True)
    image_format_label = serializers.CharField(
        source="get_image_format_display",
        read_only=True,
    )
    mime_type = serializers.CharField(read_only=True)
    file_size = serializers.IntegerField(read_only=True)
    width = serializers.IntegerField(read_only=True)
    height = serializers.IntegerField(read_only=True)
    uploaded_by_id = serializers.IntegerField(
        read_only=True,
        allow_null=True,
    )
    uploaded_by_username = serializers.CharField(
        source="uploaded_by.username",
        read_only=True,
        allow_null=True,
    )
    uploaded_by_nickname = serializers.CharField(
        source="uploaded_by.nickname",
        read_only=True,
        allow_null=True,
    )
    created_at = serializers.DateTimeField(read_only=True)
    updated_at = serializers.DateTimeField(read_only=True)


class ImageAssetUploadSerializer(serializers.Serializer):
    """检查并保存单张公共图片。"""

    file = serializers.ImageField()

    def validate_file(self, value):
        """按照真实图片内容检查格式、大小和尺寸。"""
        # 必须在修改 value.name 之前保存原始名称，供资源列表搜索和展示。
        self.original_filename = Path(value.name).name[:255]

        try:
            # 公共校验会真正解码图片，不能只相信 .jpg 后缀或请求 MIME。
            self.image_metadata = validate_uploaded_image(
                value,
                max_size=IMAGE_ASSET_MAX_SIZE,
                max_width=IMAGE_ASSET_MAX_WIDTH,
                max_height=IMAGE_ASSET_MAX_HEIGHT,
                allowed_formats=IMAGE_ASSET_ALLOWED_FORMATS,
            )
        except UploadedImageValidationError as exc:
            raise serializers.ValidationError(
                str(exc)
            ) from exc

        # 用户的文件名只留作展示。真正保存时只把可信后缀交给 upload_to。
        value.name = (
            "image"
            f"{self.image_metadata['extension']}"
        )

        return value

    def create(self, validated_data):
        """把校验结果交给服务层统一保存。"""
        image_format = self.image_metadata["format"]

        # 序列化器只负责输入校验；文件上传、数据库事务和审计由服务层统一处理。
        return create_image_asset(
            uploaded_file=validated_data["file"],
            original_filename=self.original_filename,
            image_format=IMAGE_FORMAT_NAMES[image_format],
            mime_type=IMAGE_MIME_TYPES[image_format],
            file_size=validated_data["file"].size,
            width=self.image_metadata["width"],
            height=self.image_metadata["height"],
            operator=self.context["request"].user,
            audit_context=self.context.get("audit_context"),
        )
