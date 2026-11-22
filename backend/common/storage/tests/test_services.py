"""
-*- coding: utf-8 -*-
@File  : test_services.py
@Author: 61ackPink
@Time  : 2026/11/17
@Desc  : 公共文件删除与持久化补偿测试
"""

from io import StringIO
from unittest.mock import patch

from django.core.files.storage import storages
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import transaction
from django.test import TestCase, TransactionTestCase

from common.storage import (
    PRIVATE_MEDIA_STORAGE_ALIAS,
    PUBLIC_MEDIA_STORAGE_ALIAS,
    PendingStorageDeletion,
    delete_storage_object_safely,
)


class StorageServiceTests(TestCase):
    """文件删除失败补偿规则。"""

    def setUp(self):
        """使用测试设置中的内存公共存储。"""
        self.storage = storages[PUBLIC_MEDIA_STORAGE_ALIAS]
        self.object_name = "users/avatars/test.png"

    def test_delete_success_returns_true_without_pending_record(self):
        """存储删除成功时不应创建待清理记录。"""
        with patch.object(self.storage, "delete") as mocked_delete:
            result = delete_storage_object_safely(
                PUBLIC_MEDIA_STORAGE_ALIAS,
                self.object_name,
            )

        self.assertTrue(result)
        mocked_delete.assert_called_once_with(self.object_name)
        self.assertFalse(PendingStorageDeletion.objects.exists())

    def test_delete_failure_registers_stable_storage_location(self):
        """删除失败时只持久化逻辑存储名、对象键和脱敏错误。"""
        with patch.object(
            self.storage,
            "delete",
            side_effect=RuntimeError("provider secret response"),
        ):
            with self.assertLogs(
                "common.storage.services",
                level="ERROR",
            ):
                result = delete_storage_object_safely(
                    PUBLIC_MEDIA_STORAGE_ALIAS,
                    self.object_name,
                )

        self.assertFalse(result)
        pending_deletion = PendingStorageDeletion.objects.get()
        self.assertEqual(
            pending_deletion.storage_alias,
            PUBLIC_MEDIA_STORAGE_ALIAS,
        )
        self.assertEqual(pending_deletion.object_name, self.object_name)
        self.assertEqual(pending_deletion.attempt_count, 1)
        self.assertEqual(
            pending_deletion.last_error,
            "RuntimeError: 文件删除失败。",
        )
        self.assertNotIn("secret", pending_deletion.last_error)

    def test_private_object_delete_reuses_pending_cleanup_service(self):
        """私有附件对象删除失败时复用同一持久补偿机制。"""
        private_storage = storages[PRIVATE_MEDIA_STORAGE_ALIAS]
        object_name = "products/attachments/private.pdf"

        with patch.object(
            private_storage,
            "delete",
            side_effect=OSError("private provider unavailable"),
        ):
            with self.assertLogs(
                "common.storage.services",
                level="ERROR",
            ):
                result = delete_storage_object_safely(
                    PRIVATE_MEDIA_STORAGE_ALIAS,
                    object_name,
                )

        self.assertFalse(result)
        pending_deletion = PendingStorageDeletion.objects.get()
        self.assertEqual(
            pending_deletion.storage_alias,
            PRIVATE_MEDIA_STORAGE_ALIAS,
        )
        self.assertEqual(pending_deletion.object_name, object_name)

    def test_repeated_failure_reuses_pending_record(self):
        """同一对象重复失败时只增加尝试次数，不创建重复任务。"""
        with patch.object(
            self.storage,
            "delete",
            side_effect=OSError("storage unavailable"),
        ):
            with self.assertLogs(
                "common.storage.services",
                level="ERROR",
            ):
                delete_storage_object_safely(
                    PUBLIC_MEDIA_STORAGE_ALIAS,
                    self.object_name,
                )
                delete_storage_object_safely(
                    PUBLIC_MEDIA_STORAGE_ALIAS,
                    self.object_name,
                )

        self.assertEqual(PendingStorageDeletion.objects.count(), 1)
        self.assertEqual(
            PendingStorageDeletion.objects.get().attempt_count,
            2,
        )

    def test_missing_object_is_an_idempotent_success(self):
        """存储报告对象不存在时视为已经完成清理。"""
        with patch.object(
            self.storage,
            "delete",
            side_effect=FileNotFoundError,
        ):
            result = delete_storage_object_safely(
                PUBLIC_MEDIA_STORAGE_ALIAS,
                self.object_name,
            )

        self.assertTrue(result)
        self.assertFalse(PendingStorageDeletion.objects.exists())

    def test_registration_failure_is_logged_without_raising(self):
        """删除和任务登记同时失败时返回失败并留下可定位日志。"""
        with patch.object(
            self.storage,
            "delete",
            side_effect=OSError("storage unavailable"),
        ):
            with patch(
                "common.storage.services."
                "register_pending_storage_deletion",
                side_effect=RuntimeError("database unavailable"),
            ):
                with self.assertLogs(
                    "common.storage.services",
                    level="CRITICAL",
                ) as captured_logs:
                    result = delete_storage_object_safely(
                        PUBLIC_MEDIA_STORAGE_ALIAS,
                        self.object_name,
                    )

        self.assertFalse(result)
        self.assertFalse(PendingStorageDeletion.objects.exists())
        self.assertIn(PUBLIC_MEDIA_STORAGE_ALIAS, captured_logs.output[-1])
        self.assertIn(self.object_name, captured_logs.output[-1])

    def test_retry_command_removes_object_and_pending_record(self):
        """重试命令删除成功后应移除待清理记录。"""
        PendingStorageDeletion.objects.create(
            storage_alias=PUBLIC_MEDIA_STORAGE_ALIAS,
            object_name=self.object_name,
            attempt_count=1,
        )
        output = StringIO()

        with patch.object(self.storage, "delete") as mocked_delete:
            call_command(
                "retry_pending_storage_deletions",
                stdout=output,
            )

        mocked_delete.assert_called_once_with(self.object_name)
        self.assertFalse(PendingStorageDeletion.objects.exists())
        self.assertIn("成功 1", output.getvalue())

    def test_retry_command_keeps_failed_record_for_next_run(self):
        """重试仍失败时保留记录并增加尝试次数。"""
        pending_deletion = PendingStorageDeletion.objects.create(
            storage_alias=PUBLIC_MEDIA_STORAGE_ALIAS,
            object_name=self.object_name,
            attempt_count=1,
        )

        with patch.object(
            self.storage,
            "delete",
            side_effect=OSError("storage unavailable"),
        ):
            with self.assertLogs(
                "common.storage.services",
                level="ERROR",
            ):
                with self.assertRaises(CommandError):
                    call_command("retry_pending_storage_deletions")

        pending_deletion.refresh_from_db()
        self.assertEqual(pending_deletion.attempt_count, 2)
        self.assertEqual(
            pending_deletion.last_error,
            "OSError: 文件删除失败。",
        )


class OuterTransactionRollbackTests(TransactionTestCase):
    """调用方外层事务回滚时保留可执行的人工补偿信息。"""

    def test_outer_rollback_logs_location_for_direct_retry(self):
        storage = storages[PUBLIC_MEDIA_STORAGE_ALIAS]
        object_name = "users/avatars/outer-rollback.png"

        with self.assertRaises(RuntimeError):
            with transaction.atomic():
                with patch.object(
                    storage,
                    "delete",
                    side_effect=OSError("storage unavailable"),
                ):
                    with self.assertLogs(
                        "common.storage.services",
                        level="CRITICAL",
                    ) as captured_logs:
                        result = delete_storage_object_safely(
                            PUBLIC_MEDIA_STORAGE_ALIAS,
                            object_name,
                        )

                self.assertFalse(result)
                self.assertTrue(PendingStorageDeletion.objects.exists())
                raise RuntimeError("rollback outer transaction")

        self.assertFalse(PendingStorageDeletion.objects.exists())
        self.assertIn(
            PUBLIC_MEDIA_STORAGE_ALIAS,
            captured_logs.output[-1],
        )
        self.assertIn(object_name, captured_logs.output[-1])
