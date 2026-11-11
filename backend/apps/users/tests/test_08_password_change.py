"""
-*- coding: utf-8 -*-
@File  : test_08_password_change.py
@Author: 61ackPink
@Time  : 2026/10/23
@Desc  : 修改密码测试
"""

from unittest.mock import patch

from django.test import TestCase
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIClient, APIRequestFactory

from apps.audit.models import OperationLog
from apps.users.api.serializers import PasswordChangeSerializer
from apps.users.exceptions import PasswordChangeError
from apps.users.models import User
from apps.users.services import change_password


class PasswordChangeTests(TestCase):
    """修改密码测试。"""

    def setUp(self):
        """创建测试用户。"""
        self.old_password = "OldSecurePassword123!"
        self.new_password = "UnrelatedCredential456!"

        self.user = User(
            username="PasswordUser",
            nickname="密码测试用户",
            status=User.Status.ACTIVE,
        )
        self.user.set_password(self.old_password)
        self.user.save()

    def test_change_password(self):
        """密码修改后，新密码应该可以使用。"""
        old_token_version = self.user.token_version

        change_password(
            user=self.user,
            old_password=self.old_password,
            new_password=self.new_password,
        )

        self.user.refresh_from_db()

        self.assertTrue(
            self.user.check_password(self.new_password)
        )
        self.assertFalse(
            self.user.check_password(self.old_password)
        )
        self.assertEqual(
            self.user.token_version,
            old_token_version + 1,
        )

        operation_log = OperationLog.objects.get(
            action="users.password_change",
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
        self.assertNotIn(
            "password",
            str(operation_log.changes).lower(),
        )

    def test_password_change_api_records_request_context(self):
        """密码接口应把安全的请求信息写入日志。"""
        client = APIClient()
        client.force_authenticate(self.user)

        response = client.post(
            "/api/users/password/change/",
            {
                "old_password": self.old_password,
                "new_password": self.new_password,
                "confirm_password": self.new_password,
            },
            format="json",
            REMOTE_ADDR="127.0.0.3",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        operation_log = OperationLog.objects.get(
            action="users.password_change",
        )
        self.assertEqual(operation_log.ip_address, "127.0.0.3")
        self.assertEqual(operation_log.request_method, "POST")
        self.assertEqual(
            operation_log.request_path,
            "/api/users/password/change/",
        )

    @patch(
        "apps.users.services.password_service.create_operation_log",
        side_effect=RuntimeError("日志写入失败"),
    )
    def test_password_change_rolls_back_when_log_fails(
        self,
        mocked_create_log,
    ):
        """日志失败时密码和 Token 版本都不能改变。"""
        old_token_version = self.user.token_version

        with self.assertRaises(RuntimeError):
            change_password(
                user=self.user,
                old_password=self.old_password,
                new_password=self.new_password,
                audit_context={},
            )

        self.user.refresh_from_db()
        self.assertTrue(
            self.user.check_password(self.old_password),
        )
        self.assertFalse(
            self.user.check_password(self.new_password),
        )
        self.assertEqual(
            self.user.token_version,
            old_token_version,
        )
        self.assertFalse(OperationLog.objects.exists())
        mocked_create_log.assert_called_once()

    def test_old_password_is_wrong(self):
        """旧密码错误时，不能修改密码。"""
        with self.assertRaises(PasswordChangeError) as context:
            change_password(
                user=self.user,
                old_password="WrongPassword123!",
                new_password=self.new_password,
            )

        self.assertEqual(
            context.exception.code,
            "invalid_old_password",
        )

    def test_new_password_cannot_be_the_same(self):
        """新密码不能和旧密码相同。"""
        with self.assertRaises(PasswordChangeError) as context:
            change_password(
                user=self.user,
                old_password=self.old_password,
                new_password=self.old_password,
            )

        self.assertEqual(
            context.exception.code,
            "password_unchanged",
        )

    def test_two_new_passwords_must_match(self):
        """两次输入的新密码必须相同。"""
        request = APIRequestFactory().post(
            "/api/users/password/change/"
        )
        request.user = self.user

        serializer = PasswordChangeSerializer(
            data={
                "old_password": self.old_password,
                "new_password": self.new_password,
                "confirm_password": "DifferentPassword789!",
            },
            context={
                "request": request,
            },
        )

        with self.assertRaises(ValidationError):
            serializer.is_valid(raise_exception=True)
