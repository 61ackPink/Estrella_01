"""
-*- coding: utf-8 -*-
@File  : test_13_user_profile.py
@Author: 61ackPink
@Time  : 2026/11/11
@Desc  : 用户个人资料修改日志测试
"""

from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework import status
from rest_framework.test import APIClient

from apps.audit.models import OperationLog
from apps.users.models import User
from apps.users.services import update_user_profile
from common.storage import PendingStorageDeletion


class UserProfileLogTests(TestCase):
    """用户修改个人资料操作日志测试。"""

    @classmethod
    def setUpClass(cls):
        """使用临时目录保存测试头像。"""
        cls.media_directory = TemporaryDirectory()
        cls.media_override = override_settings(
            MEDIA_ROOT=cls.media_directory.name,
        )
        cls.media_override.enable()
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        """清理测试头像目录。"""
        super().tearDownClass()
        cls.media_override.disable()
        cls.media_directory.cleanup()

    def setUp(self):
        """创建当前登录用户。"""
        self.client = APIClient()
        self.user = User.objects.create(
            username="ProfileUser",
            nickname="旧昵称",
            email="old-profile@example.com",
            status=User.Status.ACTIVE,
        )
        self.client.force_authenticate(self.user)

    def test_update_nickname_and_email_creates_log(self):
        """修改昵称和邮箱时应记录前后值与请求信息。"""
        response = self.client.patch(
            "/api/users/me/",
            {
                "nickname": "新昵称",
                "email": "new-profile@example.com",
            },
            format="json",
            REMOTE_ADDR="127.0.0.2",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        operation_log = OperationLog.objects.get(
            action="users.profile_update",
        )
        self.assertEqual(operation_log.operator_id, self.user.pk)
        self.assertEqual(
            operation_log.target_id,
            str(self.user.pk),
        )
        self.assertEqual(
            operation_log.changes["nickname"],
            {
                "before": "旧昵称",
                "after": "新昵称",
            },
        )
        self.assertEqual(
            operation_log.changes["email"],
            {
                "before": "old-profile@example.com",
                "after": "new-profile@example.com",
            },
        )
        self.assertEqual(operation_log.ip_address, "127.0.0.2")
        self.assertEqual(operation_log.request_method, "PATCH")
        self.assertEqual(operation_log.request_path, "/api/users/me/")

    def test_unchanged_profile_does_not_create_log(self):
        """提交相同资料时不应产生操作日志。"""
        response = self.client.patch(
            "/api/users/me/",
            {
                "nickname": self.user.nickname,
                "email": self.user.email,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(OperationLog.objects.exists())

    def test_clear_avatar_records_state_without_file_path(self):
        """清空头像只记录状态，不记录头像文件路径。"""
        self.user.avatar.save(
            "old.png",
            ContentFile(b"old-avatar"),
            save=True,
        )
        old_avatar_name = self.user.avatar.name
        avatar_storage = self.user.avatar.storage

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.patch(
                "/api/users/me/",
                {
                    "avatar": None,
                },
                format="json",
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        operation_log = OperationLog.objects.get(
            action="users.profile_update",
        )
        self.assertEqual(
            operation_log.changes["avatar"],
            {
                "before": True,
                "after": False,
                "operation": "cleared",
            },
        )
        self.assertNotIn(old_avatar_name, str(operation_log.changes))
        self.assertFalse(avatar_storage.exists(old_avatar_name))

    @patch(
        "apps.users.services.user_service.create_operation_log",
        side_effect=RuntimeError("日志写入失败"),
    )
    def test_avatar_update_rolls_back_and_removes_new_file(
        self,
        mocked_create_log,
    ):
        """日志失败时恢复旧头像并清理新上传文件。"""
        self.user.avatar.save(
            "old.png",
            ContentFile(b"old-avatar"),
            save=True,
        )
        old_avatar_name = self.user.avatar.name
        avatar_storage = self.user.avatar.storage

        with self.assertRaises(RuntimeError):
            update_user_profile(
                user=self.user,
                avatar=SimpleUploadedFile(
                    "new.png",
                    b"new-avatar",
                    content_type="image/png",
                ),
                audit_context={},
            )

        new_avatar_name = self.user.avatar.name
        self.user.refresh_from_db()

        self.assertEqual(self.user.avatar.name, old_avatar_name)
        self.assertTrue(avatar_storage.exists(old_avatar_name))
        self.assertFalse(avatar_storage.exists(new_avatar_name))
        self.assertFalse(OperationLog.objects.exists())
        mocked_create_log.assert_called_once()

    def test_avatar_update_database_failure_removes_written_file(self):
        """文件写入后数据库更新失败时应清理新头像并保留旧头像。"""
        self.user.avatar.save(
            "old.png",
            ContentFile(b"old-avatar"),
            save=True,
        )
        old_avatar_name = self.user.avatar.name
        avatar_storage = self.user.avatar.storage

        with patch.object(
            User,
            "_do_update",
            side_effect=RuntimeError("数据库保存失败"),
        ):
            with self.assertRaisesRegex(RuntimeError, "数据库保存失败"):
                update_user_profile(
                    user=self.user,
                    avatar=SimpleUploadedFile(
                        "new.png",
                        b"new-avatar",
                        content_type="image/png",
                    ),
                    audit_context={},
                )

        new_avatar_name = self.user.avatar.name
        self.user.refresh_from_db()

        self.assertNotEqual(new_avatar_name, old_avatar_name)
        self.assertEqual(self.user.avatar.name, old_avatar_name)
        self.assertTrue(avatar_storage.exists(old_avatar_name))
        self.assertFalse(avatar_storage.exists(new_avatar_name))
        self.assertFalse(OperationLog.objects.exists())

    @patch(
        "apps.users.services.user_service.create_operation_log",
        side_effect=RuntimeError("日志写入失败"),
    )
    def test_avatar_cleanup_failure_keeps_original_exception(
        self,
        mocked_create_log,
    ):
        """新头像清理失败时不能覆盖触发事务回滚的日志异常。"""
        self.user.avatar.save(
            "old.png",
            ContentFile(b"old-avatar"),
            save=True,
        )
        old_avatar_name = self.user.avatar.name
        avatar_storage = self.user.avatar.storage

        with patch.object(
            avatar_storage,
            "delete",
            side_effect=OSError("存储暂时不可用"),
        ) as mocked_delete:
            with self.assertLogs(
                "common.storage.services",
                level="ERROR",
            ):
                with self.assertRaisesRegex(RuntimeError, "日志写入失败"):
                    update_user_profile(
                        user=self.user,
                        avatar=SimpleUploadedFile(
                            "new.png",
                            b"new-avatar",
                            content_type="image/png",
                        ),
                        audit_context={},
                    )

        new_avatar_name = self.user.avatar.name
        self.user.refresh_from_db()

        self.assertEqual(self.user.avatar.name, old_avatar_name)
        self.assertTrue(avatar_storage.exists(old_avatar_name))
        self.assertTrue(avatar_storage.exists(new_avatar_name))
        mocked_delete.assert_called_once_with(new_avatar_name)
        mocked_create_log.assert_called_once()
        pending_deletion = PendingStorageDeletion.objects.get()
        self.assertEqual(pending_deletion.storage_alias, "public_media")
        self.assertEqual(pending_deletion.object_name, new_avatar_name)

        avatar_storage.delete(new_avatar_name)
