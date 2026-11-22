"""
-*- coding: utf-8 -*-
@File  : test_private_access.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 私有文件短期签名访问服务测试
"""

from datetime import timedelta
from unittest.mock import Mock, patch

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, override_settings
from django.utils import timezone

from common.storage import (
    PRIVATE_MEDIA_STORAGE_ALIAS,
    PrivateStorageAccessError,
    create_private_storage_access,
    get_private_media_storage,
)


class PrivateStorageAccessTests(SimpleTestCase):
    """私有文件只生成短期签名地址且不泄露供应商错误。"""

    @override_settings(PRIVATE_STORAGE_URL_EXPIRE_SECONDS=300)
    @patch(
        "common.storage.private_access.get_private_media_storage",
    )
    def test_access_uses_get_signature_and_download_name(
        self,
        mocked_get_storage,
    ):
        """签名参数包含有效期和安全下载文件名。"""
        storage = Mock()
        storage.url.return_value = (
            "https://private.example/file?signature=secret"
        )
        mocked_get_storage.return_value = storage
        before = timezone.now()

        result = create_private_storage_access(
            "products/attachments/2026/11/file.pdf",
            download_name="../商品说明书.pdf",
        )

        self.assertEqual(
            result.url,
            "https://private.example/file?signature=secret",
        )
        self.assertGreaterEqual(
            result.expires_at,
            before + timedelta(seconds=299),
        )
        call = storage.url.call_args
        self.assertEqual(
            call.args[0],
            "products/attachments/2026/11/file.pdf",
        )
        self.assertEqual(call.kwargs["expire"], 300)
        self.assertEqual(call.kwargs["http_method"], "GET")
        disposition = call.kwargs["parameters"][
            "ResponseContentDisposition"
        ]
        self.assertIn("attachment", disposition)
        self.assertNotIn("..", disposition)

    def test_invalid_object_names_are_rejected_before_storage_access(self):
        """空值、绝对路径和目录穿越不能进入存储后端。"""
        for object_name in {
            "",
            "/private/file.pdf",
            "../private/file.pdf",
            "private/../file.pdf",
            "private/folder/",
        }:
            with self.subTest(object_name=object_name):
                with self.assertRaises(
                    PrivateStorageAccessError,
                ) as caught:
                    create_private_storage_access(object_name)
                self.assertEqual(
                    caught.exception.code,
                    "private_storage_object_name_invalid",
                )

    def test_expiry_outside_safe_range_is_rejected(self):
        """调用方不能生成过短、过长或非整数有效期。"""
        for expires_in in {True, 59, 3601, "300"}:
            with self.subTest(expires_in=expires_in):
                with self.assertRaises(
                    PrivateStorageAccessError,
                ) as caught:
                    create_private_storage_access(
                        "products/attachments/file.pdf",
                        expires_in=expires_in,
                    )
                self.assertEqual(
                    caught.exception.code,
                    "private_storage_expiry_invalid",
                )

    @patch(
        "common.storage.private_access.get_private_media_storage",
    )
    def test_backend_without_signed_urls_is_rejected(
        self,
        mocked_get_storage,
    ):
        """本地或测试私有存储不能伪装成公开下载地址。"""
        storage = Mock()
        storage.url.side_effect = NotImplementedError
        mocked_get_storage.return_value = storage

        with self.assertRaises(
            PrivateStorageAccessError,
        ) as caught:
            create_private_storage_access(
                "products/attachments/file.pdf",
            )

        self.assertEqual(
            caught.exception.code,
            "private_storage_signed_url_unsupported",
        )

    @patch(
        "common.storage.private_access.get_private_media_storage",
    )
    def test_provider_failure_returns_stable_error_without_secret(
        self,
        mocked_get_storage,
    ):
        """供应商错误只进入服务日志，不进入业务错误消息。"""
        storage = Mock()
        storage.url.side_effect = RuntimeError(
            "provider token secret",
        )
        mocked_get_storage.return_value = storage

        with self.assertLogs(
            "common.storage.private_access",
            level="ERROR",
        ):
            with self.assertRaises(
                PrivateStorageAccessError,
            ) as caught:
                create_private_storage_access(
                    "products/attachments/file.pdf",
                )

        self.assertEqual(
            caught.exception.code,
            "private_storage_access_failed",
        )
        self.assertNotIn("secret", str(caught.exception))

    @override_settings(
        STORAGES={
            "default": {
                "BACKEND": (
                    "django.core.files.storage.InMemoryStorage"
                ),
            },
        }
    )
    def test_missing_private_alias_never_falls_back_to_default(self):
        """私有别名缺失时明确报错，不能返回默认公共存储。"""
        with self.assertRaisesMessage(
            ImproperlyConfigured,
            "PRIVATE_STORAGE_BUCKET",
        ):
            get_private_media_storage()

    @override_settings(
        STORAGES={
            "default": {
                "BACKEND": (
                    "django.core.files.storage.InMemoryStorage"
                ),
            },
            "private_media": {
                "BACKEND": (
                    "common.storage.backends.PrivateInMemoryStorage"
                ),
            },
        }
    )
    def test_private_memory_backend_cannot_generate_public_url(self):
        """自动测试私有后端与本地后端保持相同访问边界。"""
        private_storage = get_private_media_storage()

        with self.assertRaises(NotImplementedError):
            private_storage.url(
                f"{PRIVATE_MEDIA_STORAGE_ALIAS}/file.pdf"
            )
