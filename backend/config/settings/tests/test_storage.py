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
    build_memory_storages,
    build_r2_storages,
)


class StorageSettingsTests(SimpleTestCase):
    """存储供应商配置只影响适配层。"""

    def test_local_storage_exposes_stable_aliases(self):
        """本地模式和对象存储使用相同逻辑名称。"""
        storages = build_local_storages(
            private_root="D:/estrella/private_media",
        )

        self.assertIn("default", storages)
        self.assertIn("public_media", storages)
        self.assertIn("private_media", storages)
        self.assertEqual(
            storages["public_media"]["BACKEND"],
            "django.core.files.storage.FileSystemStorage",
        )
        self.assertEqual(
            storages["private_media"]["BACKEND"],
            "common.storage.backends.PrivateFileSystemStorage",
        )
        self.assertEqual(
            storages["private_media"]["OPTIONS"]["location"],
            "D:/estrella/private_media",
        )

    def test_memory_storage_exposes_private_alias_without_public_url(self):
        """自动测试配置使用独立的私有内存存储后端。"""
        storages = build_memory_storages()

        self.assertEqual(
            storages["private_media"]["BACKEND"],
            "common.storage.backends.PrivateInMemoryStorage",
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
            private_bucket_name="estrella-private",
            private_url_expire=300,
        )
        public_options = storages["public_media"]["OPTIONS"]
        private_options = storages["private_media"]["OPTIONS"]

        self.assertEqual(
            public_options["bucket_name"],
            "estrella-public",
        )
        self.assertEqual(
            public_options["custom_domain"],
            "pub-example.r2.dev",
        )
        self.assertFalse(public_options["querystring_auth"])
        self.assertFalse(public_options["file_overwrite"])
        self.assertEqual(
            private_options["bucket_name"],
            "estrella-private",
        )
        self.assertTrue(private_options["querystring_auth"])
        self.assertEqual(private_options["querystring_expire"], 300)
        self.assertNotIn("custom_domain", private_options)

    def test_r2_without_private_bucket_does_not_reuse_public_bucket(self):
        """私有桶缺失时不创建私有别名，也不回退到公共桶。"""
        storages = build_r2_storages(
            access_key="access-key",
            secret_key="secret-key",
            endpoint_url=(
                "https://account-id.r2.cloudflarestorage.com"
            ),
            bucket_name="estrella-public",
            public_base_url="https://pub-example.r2.dev",
        )

        self.assertNotIn("private_media", storages)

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
                private_bucket_name="estrella-private",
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
                private_bucket_name="estrella-private",
            )

    def test_private_url_expiry_must_stay_in_safe_range(self):
        """私有签名地址有效期不能无限延长。"""
        with self.assertRaises(ImproperlyConfigured):
            build_r2_storages(
                access_key="access-key",
                secret_key="secret-key",
                endpoint_url=(
                    "https://account-id.r2.cloudflarestorage.com"
                ),
                bucket_name="estrella-public",
                public_base_url="https://pub-example.r2.dev",
                private_bucket_name="estrella-private",
                private_url_expire=3601,
            )
