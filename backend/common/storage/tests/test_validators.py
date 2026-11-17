"""
-*- coding: utf-8 -*-
@File  : test_validators.py
@Author: 61ackPink
@Time  : 2026/11/17
@Desc  : 上传图片公共校验测试
"""

from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase
from PIL import Image

from common.storage import (
    UploadedImageValidationError,
    validate_uploaded_image,
)


def build_image_file(
    *,
    name="image.png",
    image_format="PNG",
    size=(32, 32),
):
    """生成测试使用的真实图片文件。"""
    content = BytesIO()
    Image.new("RGB", size, color="white").save(
        content,
        format=image_format,
    )

    return SimpleUploadedFile(
        name,
        content.getvalue(),
        content_type=f"image/{image_format.lower()}",
    )


class UploadedImageValidatorTests(SimpleTestCase):
    """图片内容和限制校验。"""

    def test_valid_png_returns_metadata_and_restores_position(self):
        """有效图片返回元数据且不改变文件读取位置。"""
        uploaded_file = build_image_file()
        uploaded_file.seek(5)

        metadata = validate_uploaded_image(
            uploaded_file,
            max_size=2 * 1024 * 1024,
            max_width=4096,
            max_height=4096,
        )

        self.assertEqual(metadata["format"], "PNG")
        self.assertEqual(metadata["width"], 32)
        self.assertEqual(metadata["height"], 32)
        self.assertEqual(uploaded_file.tell(), 5)

    def test_oversized_file_is_rejected(self):
        """超过大小限制时在解码前拒绝。"""
        uploaded_file = build_image_file()
        uploaded_file.size = 2 * 1024 * 1024 + 1

        with self.assertRaisesMessage(
            UploadedImageValidationError,
            "图片不能超过 2 MB。",
        ):
            validate_uploaded_image(
                uploaded_file,
                max_size=2 * 1024 * 1024,
                max_width=4096,
                max_height=4096,
            )

    def test_real_format_returns_canonical_extension(self):
        """真实格式决定存储使用的规范扩展名。"""
        uploaded_file = build_image_file(
            name="fake.jpg",
            image_format="PNG",
        )

        metadata = validate_uploaded_image(
            uploaded_file,
            max_size=2 * 1024 * 1024,
            max_width=4096,
            max_height=4096,
        )

        self.assertEqual(metadata["format"], "PNG")
        self.assertEqual(metadata["extension"], ".png")

    def test_excessive_dimensions_are_rejected(self):
        """图片任一边超过限制时拒绝。"""
        uploaded_file = build_image_file(size=(65, 32))

        with self.assertRaisesMessage(
            UploadedImageValidationError,
            "图片尺寸不能超过 64 × 64。",
        ):
            validate_uploaded_image(
                uploaded_file,
                max_size=2 * 1024 * 1024,
                max_width=64,
                max_height=64,
            )

    def test_invalid_content_is_rejected(self):
        """不能只根据扩展名伪装成图片。"""
        uploaded_file = SimpleUploadedFile(
            "fake.png",
            b"not-an-image",
            content_type="image/png",
        )

        with self.assertRaisesMessage(
            UploadedImageValidationError,
            "上传的文件不是有效图片。",
        ):
            validate_uploaded_image(
                uploaded_file,
                max_size=2 * 1024 * 1024,
                max_width=4096,
                max_height=4096,
            )
