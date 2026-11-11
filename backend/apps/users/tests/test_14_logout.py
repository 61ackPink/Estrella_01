"""
-*- coding: utf-8 -*-
@File  : test_14_logout.py
@Author: 61ackPink
@Time  : 2026/11/11
@Desc  : 用户退出全部登录状态日志测试
"""

from unittest.mock import patch

from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.audit.models import OperationLog
from apps.users.models import User
from apps.users.services import logout_user


class UserLogoutLogTests(TestCase):
    """用户退出全部登录状态操作日志测试。"""

    def setUp(self):
        """创建当前登录用户。"""
        self.client = APIClient()
        self.user = User.objects.create(
            username="LogoutUser",
            nickname="退出测试用户",
            status=User.Status.ACTIVE,
        )
        self.client.force_authenticate(self.user)

    def test_logout_invalidates_tokens_and_creates_log(self):
        """退出成功后应增加 Token 版本并记录请求信息。"""
        old_token_version = self.user.token_version

        response = self.client.post(
            "/api/users/logout/",
            REMOTE_ADDR="127.0.0.4",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertEqual(
            self.user.token_version,
            old_token_version + 1,
        )

        operation_log = OperationLog.objects.get(
            action="users.logout_all",
        )
        self.assertEqual(operation_log.operator_id, self.user.pk)
        self.assertEqual(
            operation_log.target_id,
            str(self.user.pk),
        )
        self.assertEqual(
            operation_log.changes["token_version"],
            {
                "before": old_token_version,
                "after": old_token_version + 1,
            },
        )
        self.assertTrue(
            operation_log.changes["active_sessions"]["invalidated"],
        )
        self.assertEqual(operation_log.ip_address, "127.0.0.4")
        self.assertEqual(operation_log.request_method, "POST")
        self.assertEqual(
            operation_log.request_path,
            "/api/users/logout/",
        )

    @patch(
        "apps.users.services.logout_service.create_operation_log",
        side_effect=RuntimeError("日志写入失败"),
    )
    def test_logout_rolls_back_when_log_fails(
        self,
        mocked_create_log,
    ):
        """日志失败时 Token 版本不能改变。"""
        old_token_version = self.user.token_version

        with self.assertRaises(RuntimeError):
            logout_user(
                user=self.user,
                audit_context={},
            )

        self.user.refresh_from_db()
        self.assertEqual(
            self.user.token_version,
            old_token_version,
        )
        self.assertFalse(OperationLog.objects.exists())
        mocked_create_log.assert_called_once()
