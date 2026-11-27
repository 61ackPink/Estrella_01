"""
-*- coding: utf-8 -*-
@File  : test_12_user_delete.py
@Author: 61ackPink
@Time  : 2026/11/05
@Desc  : 用户删除测试
"""

from unittest.mock import patch

from django.test import TestCase

from apps.audit.models import OperationLog
from apps.users.exceptions import UserManageError
from apps.users.models import RegistrationAttempt, User
from apps.users.services import delete_managed_user
from common.storage import PendingStorageDeletion


class UserDeleteTests(TestCase):
    """用户删除规则测试。"""

    def setUp(self):
        """创建执行删除操作的根管理员。"""
        self.operator = self.create_user(
            username="DeleteRoot",
            user_status=User.Status.ACTIVE,
            is_root=True,
        )

    @staticmethod
    def create_user(*, username, user_status, is_root=False):
        """创建测试用户。"""
        user = User(
            username=username,
            nickname=username,
            status=user_status,
            is_root=is_root,
        )
        user.set_password("SecurePassword123!")
        user.save()

        return user

    def test_pending_user_can_be_deleted(self):
        """待审核用户可以删除。"""
        user = self.create_user(
            username="PendingDelete",
            user_status=User.Status.PENDING_REVIEW,
        )
        user_id = user.pk

        delete_managed_user(
            user_id=user_id,
            operator=self.operator,
        )

        self.assertFalse(User.objects.filter(pk=user_id).exists())

        operation_log = OperationLog.objects.get(
            action="users.delete",
            target_type="user",
            target_id=str(user_id),
        )
        self.assertEqual(
            operation_log.operator_id,
            self.operator.pk,
        )
        self.assertEqual(
            operation_log.target_name,
            "PendingDelete",
        )
        self.assertEqual(
            operation_log.changes["user"]["before"]["status"],
            User.Status.PENDING_REVIEW,
        )

    def test_rejected_user_can_be_deleted(self):
        """审核拒绝的用户可以删除。"""
        user = self.create_user(
            username="RejectedDelete",
            user_status=User.Status.REJECTED,
        )
        user_id = user.pk

        delete_managed_user(
            user_id=user_id,
            operator=self.operator,
        )

        self.assertFalse(User.objects.filter(pk=user_id).exists())

        operation_log = OperationLog.objects.get(
            action="users.delete",
            target_id=str(user_id),
        )
        self.assertEqual(
            operation_log.changes["user"]["before"]["status"],
            User.Status.REJECTED,
        )

    def test_avatar_delete_failure_keeps_location_after_user_deleted(self):
        """用户删除提交后头像清理失败时应登记稳定对象键。"""
        user = self.create_user(
            username="AvatarDeleteFailure",
            user_status=User.Status.PENDING_REVIEW,
        )
        user.avatar = "users/avatars/delete-failure.png"
        user.save(update_fields=["avatar"])
        user_id = user.pk
        avatar_name = user.avatar.name
        avatar_storage = user.avatar.storage

        with patch.object(
            avatar_storage,
            "delete",
            side_effect=OSError("storage unavailable"),
        ):
            with self.assertLogs(
                "common.storage.services",
                level="ERROR",
            ):
                with self.captureOnCommitCallbacks(execute=True):
                    delete_managed_user(
                        user_id=user_id,
                        operator=self.operator,
                        audit_context={},
                    )

        self.assertFalse(User.objects.filter(pk=user_id).exists())
        pending_deletion = PendingStorageDeletion.objects.get()
        self.assertEqual(pending_deletion.storage_alias, "public_media")
        self.assertEqual(pending_deletion.object_name, avatar_name)

    def test_active_user_cannot_be_deleted(self):
        """正常用户不能直接删除。"""
        user = self.create_user(
            username="ActiveDelete",
            user_status=User.Status.ACTIVE,
        )

        with self.assertRaises(UserManageError) as context:
            delete_managed_user(
                user_id=user.pk,
                operator=self.operator,
            )

        self.assertEqual(
            context.exception.code,
            "user_delete_not_allowed",
        )
        self.assertTrue(User.objects.filter(pk=user.pk).exists())

    def test_disabled_user_cannot_be_deleted(self):
        """停用用户不能直接删除。"""
        user = self.create_user(
            username="DisabledDelete",
            user_status=User.Status.DISABLED,
        )

        with self.assertRaises(UserManageError):
            delete_managed_user(
                user_id=user.pk,
                operator=self.operator,
            )

        self.assertTrue(User.objects.filter(pk=user.pk).exists())

    def test_root_user_cannot_be_deleted(self):
        """根管理员不能删除。"""
        with self.assertRaises(UserManageError) as context:
            delete_managed_user(
                user_id=self.operator.pk,
                operator=self.operator,
            )

        self.assertEqual(
            context.exception.code,
            "root_user_protected",
        )

    def test_registration_attempt_is_kept_after_user_deleted(self):
        """删除用户后保留注册次数记录。"""
        user = self.create_user(
            username="AttemptDelete",
            user_status=User.Status.PENDING_REVIEW,
        )
        attempt = RegistrationAttempt.objects.create(
            user=user,
            ip_address="127.0.0.1",
            device_id="delete-test-device",
        )

        delete_managed_user(
            user_id=user.pk,
            operator=self.operator,
        )

        attempt.refresh_from_db()
        self.assertIsNone(attempt.user_id)

    @patch(
        "apps.users.services.user_manage_service."
        "create_operation_log",
        side_effect=RuntimeError("日志写入失败"),
    )
    def test_delete_rolls_back_when_log_write_fails(
        self,
        mocked_create_log,
    ):
        """日志写入失败时用户删除和头像清理都应回滚。"""
        user = self.create_user(
            username="RollbackDelete",
            user_status=User.Status.PENDING_REVIEW,
        )
        user.avatar = "users/avatars/rollback.png"
        user.save(update_fields=["avatar"])
        user_id = user.pk
        avatar_storage = user.avatar.storage

        with patch.object(avatar_storage, "delete") as mocked_delete:
            with self.captureOnCommitCallbacks(execute=True):
                with self.assertRaises(RuntimeError):
                    delete_managed_user(
                        user_id=user_id,
                        operator=self.operator,
                        audit_context={},
                    )

            mocked_delete.assert_not_called()

        self.assertTrue(User.objects.filter(pk=user_id).exists())
        self.assertEqual(OperationLog.objects.count(), 0)
        mocked_create_log.assert_called_once()
