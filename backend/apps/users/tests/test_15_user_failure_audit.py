"""
-*- coding: utf-8 -*-
@File  : test_15_user_failure_audit.py
@Author: 61ackPink
@Time  : 2026/11/11
@Desc  : 高风险用户管理失败日志测试
"""

from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.audit.models import OperationLog
from apps.users.models import User


class UserFailureAuditTests(TestCase):
    """用户审核、修改和删除失败日志测试。"""

    def setUp(self):
        """创建根管理员和正常用户。"""
        self.client = APIClient()
        self.operator = User.objects.create(
            username="FailureAuditRoot",
            nickname="失败审计根管理员",
            status=User.Status.ACTIVE,
            is_root=True,
        )
        self.target_user = User.objects.create(
            username="FailureTarget",
            nickname="失败操作目标",
            status=User.Status.ACTIVE,
        )
        self.client.force_authenticate(self.operator)

    def test_review_non_pending_user_creates_failed_log(self):
        """审核非待审核用户时应记录失败。"""
        response = self.client.post(
            f"/api/users/manage/{self.target_user.pk}/review/",
            {
                "result": "approved",
                "reason": "",
            },
            format="json",
            REMOTE_ADDR="127.0.0.8",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        operation_log = OperationLog.objects.get(
            action="users.review",
            result=OperationLog.Result.FAILED,
        )
        self.assertEqual(
            operation_log.failure_code,
            "user_not_pending",
        )
        self.assertEqual(
            operation_log.changes["attempted_result"],
            "approved",
        )
        self.assertEqual(operation_log.ip_address, "127.0.0.8")

    def test_update_root_user_creates_failed_log(self):
        """尝试修改根管理员时应记录失败。"""
        response = self.client.patch(
            f"/api/users/manage/{self.operator.pk}/",
            {
                "status": User.Status.DISABLED,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        operation_log = OperationLog.objects.get(
            action="users.update",
            result=OperationLog.Result.FAILED,
        )
        self.assertEqual(
            operation_log.failure_code,
            "root_user_protected",
        )
        self.assertEqual(
            operation_log.changes["attempted"]["status"],
            User.Status.DISABLED,
        )

    def test_delete_active_user_creates_failed_log(self):
        """尝试删除正常用户时应记录失败。"""
        response = self.client.delete(
            f"/api/users/manage/{self.target_user.pk}/",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        operation_log = OperationLog.objects.get(
            action="users.delete",
            result=OperationLog.Result.FAILED,
        )
        self.assertEqual(
            operation_log.failure_code,
            "user_delete_not_allowed",
        )
        self.assertEqual(
            operation_log.target_id,
            str(self.target_user.pk),
        )

    def test_missing_user_does_not_create_failed_log(self):
        """目标用户不存在时不记录普通 404 类失败。"""
        response = self.client.delete(
            "/api/users/manage/999999/",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(OperationLog.objects.exists())

    def test_unchanged_user_does_not_create_failed_log(self):
        """提交无变化信息时不记录失败日志。"""
        response = self.client.patch(
            f"/api/users/manage/{self.target_user.pk}/",
            {
                "status": self.target_user.status,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(OperationLog.objects.exists())
