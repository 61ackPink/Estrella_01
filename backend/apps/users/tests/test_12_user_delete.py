"""
-*- coding: utf-8 -*-
@File  : test_12_user_delete.py
@Author: 61ackPink
@Time  : 2026/11/05
@Desc  : 用户删除测试
"""

from django.test import TestCase

from apps.users.exceptions import UserManageError
from apps.users.models import RegistrationAttempt, User
from apps.users.services import delete_managed_user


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

        delete_managed_user(
            user_id=user.pk,
            operator=self.operator,
        )

        self.assertFalse(User.objects.filter(pk=user.pk).exists())

    def test_rejected_user_can_be_deleted(self):
        """审核拒绝的用户可以删除。"""
        user = self.create_user(
            username="RejectedDelete",
            user_status=User.Status.REJECTED,
        )

        delete_managed_user(
            user_id=user.pk,
            operator=self.operator,
        )

        self.assertFalse(User.objects.filter(pk=user.pk).exists())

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
