"""
-*- coding: utf-8 -*-
@File  : image_thumbnail_service.py
@Author: 61ackPink
@Time  : 2026/11/23
@Desc  : 图片资源 WebP 缩略图生成与历史回填
"""

from io import BytesIO

from django.core.files.base import ContentFile
from django.db import transaction
from PIL import Image, ImageOps, UnidentifiedImageError

from apps.assets.constants import (
    IMAGE_ASSET_THUMBNAIL_MAX_HEIGHT,
    IMAGE_ASSET_THUMBNAIL_MAX_WIDTH,
    IMAGE_ASSET_THUMBNAIL_QUALITY,
)
from apps.assets.exceptions import ImageAssetManageError
from apps.assets.models import ImageAsset
from common.storage import (
    PUBLIC_MEDIA_STORAGE_ALIAS,
    delete_storage_object_safely,
)


def generate_image_asset_thumbnail(source_file):
    """生成不放大的等比例 WebP 缩略图，并保留透明通道。"""
    original_position = source_file.tell()

    try:
        source_file.seek(0)
        with Image.open(source_file) as source_image:
            normalized_image = ImageOps.exif_transpose(source_image)
            has_transparency = (
                "A" in normalized_image.getbands()
                or "transparency" in normalized_image.info
            )
            output_image = normalized_image.convert(
                "RGBA" if has_transparency else "RGB"
            )
            output_image.thumbnail(
                (
                    IMAGE_ASSET_THUMBNAIL_MAX_WIDTH,
                    IMAGE_ASSET_THUMBNAIL_MAX_HEIGHT,
                ),
                Image.Resampling.LANCZOS,
            )

            output = BytesIO()
            output_image.save(
                output,
                format="WEBP",
                quality=IMAGE_ASSET_THUMBNAIL_QUALITY,
                method=6,
            )
    except (
        Image.DecompressionBombError,
        OSError,
        UnidentifiedImageError,
        ValueError,
    ) as exc:
        raise ImageAssetManageError(
            "图片缩略图生成失败。",
            code="image_thumbnail_generation_failed",
        ) from exc
    finally:
        source_file.seek(original_position)

    return ContentFile(
        output.getvalue(),
        name="thumbnail.webp",
    )


def backfill_image_asset_thumbnail(*, image_asset_id):
    """为一条缺少缩略图的历史资源幂等生成缩略图。"""
    pending_thumbnail = None

    try:
        with transaction.atomic():
            image_asset = ImageAsset.objects.select_for_update().get(
                pk=image_asset_id,
            )
            if image_asset.thumbnail and image_asset.thumbnail.name:
                return False

            try:
                with image_asset.file.open("rb") as source_file:
                    thumbnail_file = generate_image_asset_thumbnail(
                        source_file
                    )
            except ImageAssetManageError:
                raise
            except Exception as exc:
                raise ImageAssetManageError(
                    "历史图片原图无法读取。",
                    code="image_asset_source_unavailable",
                ) from exc

            image_asset.thumbnail = thumbnail_file
            pending_thumbnail = image_asset.thumbnail
            image_asset.save(
                update_fields=["thumbnail", "updated_at"],
            )
    except Exception:
        if (
            pending_thumbnail
            and pending_thumbnail._committed
            and pending_thumbnail.name
        ):
            delete_storage_object_safely(
                PUBLIC_MEDIA_STORAGE_ALIAS,
                pending_thumbnail.name,
            )
        raise

    return True
