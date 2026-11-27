"""
-*- coding: utf-8 -*-
@File  : test_06_thumbnail_backfill_command.py
@Author: 61ackPink
@Time  : 2026/11/23
@Desc  : 历史图片缩略图回填命令测试
"""

from io import BytesIO, StringIO

from django.core.files.base import ContentFile
from django.core.management import call_command
from django.test import TestCase
from PIL import Image

from apps.assets.models import ImageAsset
from common.storage import get_public_media_storage


class ImageAssetThumbnailBackfillCommandTests(TestCase):
    """回填命令支持预览、限量和重复执行。"""

    def create_historical_asset(self, filename):
        """创建只有原图、没有缩略图的历史资源。"""
        image_bytes = BytesIO()
        Image.new("RGB", (640, 320), color="white").save(
            image_bytes,
            format="PNG",
        )
        storage = get_public_media_storage()
        object_name = storage.save(
            f"assets/images/history/{filename}",
            ContentFile(image_bytes.getvalue()),
        )
        return ImageAsset.objects.create(
            file=object_name,
            thumbnail=None,
            original_filename=filename,
            image_format=ImageAsset.Format.PNG,
            mime_type="image/png",
            file_size=len(image_bytes.getvalue()),
            width=640,
            height=320,
        )

    def test_dry_run_and_limit_are_safe_and_idempotent(self):
        """dry-run 不写文件，limit 限量，重复执行不重复生成。"""
        first = self.create_historical_asset("first.png")
        second = self.create_historical_asset("second.png")

        dry_run_output = StringIO()
        call_command(
            "backfill_image_asset_thumbnails",
            dry_run=True,
            limit=1,
            stdout=dry_run_output,
        )
        first.refresh_from_db()
        self.assertFalse(first.thumbnail.name)
        self.assertIn("将处理 1 张", dry_run_output.getvalue())

        call_command(
            "backfill_image_asset_thumbnails",
            limit=1,
            stdout=StringIO(),
        )
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertTrue(first.thumbnail.name)
        self.assertFalse(second.thumbnail.name)

        call_command(
            "backfill_image_asset_thumbnails",
            stdout=StringIO(),
        )
        second.refresh_from_db()
        self.assertTrue(second.thumbnail.name)

        repeated_output = StringIO()
        call_command(
            "backfill_image_asset_thumbnails",
            stdout=repeated_output,
        )
        self.assertIn("成功 0", repeated_output.getvalue())

        with first.thumbnail.open("rb") as thumbnail_file:
            with Image.open(thumbnail_file) as thumbnail:
                self.assertEqual(thumbnail.format, "WEBP")
                self.assertEqual(thumbnail.size, (320, 160))
