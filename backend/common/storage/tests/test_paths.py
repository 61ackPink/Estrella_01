"""
-*- coding: utf-8 -*-
@File  : test_paths.py
@Author: 61ackPink
@Time  : 2026/11/17
@Desc  : 文件对象键生成测试
"""

from django.test import SimpleTestCase

from common.storage import build_uuid_storage_path


class StoragePathTests(SimpleTestCase):
    """公共 UUID 对象键规则。"""

    def test_path_uses_directory_uuid_and_lowercase_suffix(self):
        """对象键不保留原始名称并统一扩展名大小写。"""
        first = build_uuid_storage_path(
            "users/avatars",
            "My Avatar.PNG",
        )
        second = build_uuid_storage_path(
            "users/avatars",
            "My Avatar.PNG",
        )

        self.assertTrue(first.startswith("users/avatars/"))
        self.assertTrue(first.endswith(".png"))
        self.assertNotIn("My Avatar", first)
        self.assertNotEqual(first, second)

    def test_parent_directory_is_rejected(self):
        """目录不能通过上级路径跳出存储范围。"""
        with self.assertRaises(ValueError):
            build_uuid_storage_path("../private", "image.png")

    def test_absolute_directory_is_rejected(self):
        """对象键目录必须是相对路径。"""
        with self.assertRaises(ValueError):
            build_uuid_storage_path("/private", "image.png")
