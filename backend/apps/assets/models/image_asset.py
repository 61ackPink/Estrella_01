"""
-*- coding: utf-8 -*-
@File  : image_asset.py
@Author: 61ackPink
@Time  : 2026/11/23
@Desc  : 公共图片资源模型
"""

from pathlib import Path

from django.conf import settings
from django.db import models
from django.utils import timezone

from common.storage import (
    build_uuid_storage_path,
    get_public_media_storage,
)


def image_asset_upload_path(instance, filename):
    """按年月和 UUID 生成图片对象键。"""
    # 按年月分目录只是为了以后在对象存储中排查和迁移方便，
    # 真正避免重名的是 build_uuid_storage_path 生成的 UUID 文件名。
    current_time = timezone.now()
    directory = current_time.strftime(
        "assets/images/%Y/%m"
    )

    return build_uuid_storage_path(
        directory,
        filename,
    )


def image_asset_thumbnail_upload_path(instance, filename):
    """为 WebP 缩略图生成独立公共存储对象键。"""
    current_time = timezone.now()
    directory = current_time.strftime(
        "assets/thumbnails/%Y/%m"
    )

    return build_uuid_storage_path(
        directory,
        "thumbnail.webp",
    )


class ImageAsset(models.Model):
    """需要在后台统一管理的公共图片。"""

    class Format(models.TextChoices):
        JPEG = "jpeg", "JPEG"
        PNG = "png", "PNG"
        WEBP = "webp", "WebP"

    # file 字段在数据库中只保存对象键，例如 assets/images/2026/11/xxx.jpg。
    # 读取 file.url 时，Django Storage 才会根据 local 或 R2 生成访问地址。
    file = models.ImageField(
        "图片文件",
        upload_to=image_asset_upload_path,
        storage=get_public_media_storage,
        max_length=255,
        unique=True,
        help_text="数据库只保存对象键，完整地址由存储后端生成。",
    )
    thumbnail = models.ImageField(
        "WebP 缩略图",
        upload_to=image_asset_thumbnail_upload_path,
        storage=get_public_media_storage,
        max_length=255,
        null=True,
        blank=True,
        help_text="最大 320×320 的等比例 WebP 缩略图对象键。",
    )
    # 原始文件名只帮助用户识别图片，不能拿它当对象键，否则容易重名或带入路径。
    original_filename = models.CharField(
        "原始文件名",
        max_length=255,
        help_text="只用于识别和搜索，不作为存储对象键。",
    )
    image_format = models.CharField(
        "图片格式",
        max_length=10,
        choices=Format.choices,
    )
    mime_type = models.CharField(
        "MIME 类型",
        max_length=100,
    )
    file_size = models.PositiveBigIntegerField(
        "文件大小",
        help_text="单位为字节。",
    )
    width = models.PositiveIntegerField(
        "图片宽度",
    )
    height = models.PositiveIntegerField(
        "图片高度",
    )
    # 删除用户时保留图片资源和历史信息，只把上传人置空。
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="上传人",
        on_delete=models.SET_NULL,
        related_name="uploaded_image_assets",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(
        "创建时间",
        auto_now_add=True,
    )
    updated_at = models.DateTimeField(
        "更新时间",
        auto_now=True,
    )

    class Meta:
        db_table = "assets_image_asset"
        verbose_name = "图片资源"
        verbose_name_plural = "图片资源"
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(
                fields=["image_format", "-created_at"],
                name="asset_fmt_created_idx",
            ),
            models.Index(
                fields=["uploaded_by", "-created_at"],
                name="asset_uploader_created_idx",
            ),
        ]

    def __str__(self):
        """返回便于日志和调试识别的文件名。"""
        return self.original_filename

    def save(self, *args, **kwargs):
        """保存前只保留原始文件名，不保留用户传入的路径。"""
        # Path.name 会去掉用户可能传入的目录部分，最后再限制数据库字段长度。
        self.original_filename = Path(
            self.original_filename
        ).name.strip()[:255]

        super().save(*args, **kwargs)
