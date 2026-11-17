"""
-*- coding: utf-8 -*-
@File  : test_16_avatar_storage.py
@Author: 61ackPink
@Time  : 2026/11/17
@Desc  : 用户头像存储和安全校验测试
"""

from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase
from PIL import Image

from apps.users.api.serializers import UserUpdateSerializer
from apps.users.models import User
from common.storage import get_public_media_storage


def build_avatar(*, name="avatar.png", size=(32, 32)):
    """生成测试头像。"""
    content = BytesIO()
    Image.new("RGB", size, color="white").save(
        content,
        format="PNG",
    )

    return SimpleUploadedFile(
        name,
        content.getvalue(),
        content_type="image/png",
    )


class AvatarStorageTests(SimpleTestCase):
    """头像使用逻辑公共存储并执行后端校验。"""

    def test_avatar_field_uses_public_media_storage(self):
        """头像字段不直接依赖具体对象存储供应商。"""
        avatar_field = User._meta.get_field("avatar")

        self.assertIs(
            avatar_field._storage_callable,
            get_public_media_storage,
        )

    def test_serializer_accepts_valid_avatar(self):
        """符合限制的真实图片可以通过校验。"""
        serializer = UserUpdateSerializer(
            data={"avatar": build_avatar()},
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_serializer_rejects_excessive_dimensions(self):
        """头像尺寸必须由后端限制。"""
        serializer = UserUpdateSerializer(
            data={"avatar": build_avatar(size=(4097, 1))},
        )

        self.assertFalse(serializer.is_valid())
        self.assertEqual(
            serializer.errors["avatar"][0],
            "图片尺寸不能超过 4096 × 4096。",
        )

    def test_serializer_normalizes_suffix_from_real_format(self):
        """文件名后缀错误时按实际解码格式自动修正。"""
        serializer = UserUpdateSerializer(
            data={"avatar": build_avatar(name="avatar.jpg")},
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual(
            serializer.validated_data["avatar"].name,
            "avatar.png",
        )
