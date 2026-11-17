"""
-*- coding: utf-8 -*-
@File  : test_storage.py
@Author: 61ackPink
@Time  : 2026/11/17
@Desc  : 文件存储配置构建测试
"""

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase

from config.settings.storage import (
    build_local_storages,
    build_r2_storages,
)


class StorageSettingsTests(SimpleTestCase):
    """存储供应商配置只影响适配层。"""

    def test_local_storage_exposes_stable_aliases(self):
        """本地模式和对象存储使用相同逻辑名称。"""
        storages = build_local_storages()

        self.assertIn("default", storages)
        self.assertIn("public_media", storages)
        self.assertEqual(
            storages["public_media"]["BACKEND"],
            "django.core.files.storage.FileSystemStorage",
        )

    def test_r2_storage_uses_public_domain_without_signed_query(self):
        """R2 写入端点和公开读取域名分别配置。"""
        storages = build_r2_storages(
            access_key="access-key",
            secret_key="secret-key",
            endpoint_url=(
                "https://account-id.r2.cloudflarestorage.com"
            ),
            bucket_name="estrella-public",
            public_base_url="https://pub-example.r2.dev",
        )
        options = storages["public_media"]["OPTIONS"]

        self.assertEqual(options["bucket_name"], "estrella-public")
        self.assertEqual(
            options["custom_domain"],
            "pub-example.r2.dev",
        )
        self.assertFalse(options["querystring_auth"])
        self.assertFalse(options["file_overwrite"])

    def test_r2_storage_rejects_missing_configuration(self):
        """启用 R2 时不能静默回退到本地。"""
        with self.assertRaises(ImproperlyConfigured):
            build_r2_storages(
                access_key="",
                secret_key="secret-key",
                endpoint_url=(
                    "https://account-id.r2.cloudflarestorage.com"
                ),
                bucket_name="estrella-public",
                public_base_url="https://pub-example.r2.dev",
            )

    def test_public_base_url_cannot_include_object_path(self):
        """公开基础地址只能包含协议和域名。"""
        with self.assertRaises(ImproperlyConfigured):
            build_r2_storages(
                access_key="access-key",
                secret_key="secret-key",
                endpoint_url=(
                    "https://account-id.r2.cloudflarestorage.com"
                ),
                bucket_name="estrella-public",
                public_base_url=(
                    "https://pub-example.r2.dev/users/avatars"
                ),
            )
