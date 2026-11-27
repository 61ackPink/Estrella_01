"""
-*- coding: utf-8 -*-
@File  : test_01_image_asset_model.py
@Author: 61ackPink
@Time  : 2026/11/23
@Desc  : 图片资源模型测试
"""

from django.test import SimpleTestCase

from apps.assets.models import (
    ImageAsset,
    image_asset_thumbnail_upload_path,
    image_asset_upload_path,
)
from common.storage import get_public_media_storage


class ImageAssetModelTests(SimpleTestCase):
    """图片资源模型只依赖逻辑公共存储。"""

    def test_file_field_uses_public_media_storage(self):
        """模型不能直接绑定 R2 或其他具体供应商。"""
        file_field = ImageAsset._meta.get_field("file")
        thumbnail_field = ImageAsset._meta.get_field("thumbnail")

        self.assertIs(
            file_field._storage_callable,
            get_public_media_storage,
        )
        self.assertIs(
            thumbnail_field._storage_callable,
            get_public_media_storage,
        )

    def test_upload_path_uses_date_uuid_and_real_suffix(self):
        """对象键按年月归档，并且不包含用户原始名称。"""
        object_name = image_asset_upload_path(
            None,
            "用户上传的商品图.jpg",
        )

        self.assertRegex(
            object_name,
            r"^assets/images/\d{4}/\d{2}/[0-9a-f]{32}\.jpg$",
        )
        self.assertNotIn("用户上传的商品图", object_name)

        thumbnail_name = image_asset_thumbnail_upload_path(
            None,
            "ignored.png",
        )
        self.assertRegex(
            thumbnail_name,
            r"^assets/thumbnails/\d{4}/\d{2}/[0-9a-f]{32}\.webp$",
        )
