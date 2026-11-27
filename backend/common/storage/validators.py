"""
-*- coding: utf-8 -*-
@File  : validators.py
@Author: 61ackPink
@Time  : 2026/11/17
@Desc  : 上传图片公共校验
"""

import warnings

from PIL import Image, UnidentifiedImageError


class UploadedImageValidationError(ValueError):
    """上传图片不符合项目限制。"""


FORMAT_EXTENSIONS = {
    "JPEG": ".jpg",
    "PNG": ".png",
    "WEBP": ".webp",
}


def validate_uploaded_image(
    uploaded_file,
    *,
    max_size,
    max_width,
    max_height,
    allowed_formats=("JPEG", "PNG", "WEBP"),
):
    """检查图片内容、真实格式、文件大小和像素尺寸。"""
    if uploaded_file.size > max_size:
        max_size_mb = max_size // (1024 * 1024)
        raise UploadedImageValidationError(
            f"图片不能超过 {max_size_mb} MB。"
        )

    original_position = uploaded_file.tell()

    try:
        uploaded_file.seek(0)

        with warnings.catch_warnings():
            warnings.simplefilter(
                "error",
                Image.DecompressionBombWarning,
            )

            with Image.open(uploaded_file) as image:
                image_format = image.format
                width, height = image.size
                image.verify()
    except (
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
        OSError,
        UnidentifiedImageError,
    ) as exc:
        raise UploadedImageValidationError(
            "上传的文件不是有效图片。"
        ) from exc
    finally:
        uploaded_file.seek(original_position)

    allowed_formats = {
        str(item).upper()
        for item in allowed_formats
    }

    if image_format not in allowed_formats:
        raise UploadedImageValidationError(
            "图片只支持 JPG、PNG 和 WebP 格式。"
        )

    if width > max_width or height > max_height:
        raise UploadedImageValidationError(
            f"图片尺寸不能超过 {max_width} × {max_height}。"
        )

    return {
        "format": image_format,
        "extension": FORMAT_EXTENSIONS[image_format],
        "width": width,
        "height": height,
    }
