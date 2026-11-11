"""
-*- coding: utf-8 -*-
@File  : test_09_user_review.py
@Author: 61ackPink
@Time  : 2026/10/26
@Desc  : 用户审核测试
"""

from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase, override_settings
from rest_framework import status
from rest_framework.test import APIClient

from apps.audit.models import OperationLog
from apps.users.models import User
from apps.users.services import (
    create_access_token,
    review_user,
)


TEST_JWT_CONFIG = {
    "SECRET_KEY": (
        "test-jwt-secret-key-for-hs256-at-least-32-bytes"
    ),
    "ALGORITHM": "HS256",
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=30),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
}


@override_settings(JWT_CONFIG=TEST_JWT_CONFIG)
class UserReviewTests(TestCase):
    """用户审核测试。"""

    def setUp(self):
        """创建测试需要的用户。"""
        self.client = APIClient()

        self.root_user = self.create_user(
            username="RootReviewer",
            user_status=User.Status.ACTIVE,
            is_root=True,
        )
        self.normal_user = self.create_user(
            username="NormalReviewer",
            user_status=User.Status.ACTIVE,
        )

    def create_user(
        self,
        *,
        username,
        user_status=User.Status.PENDING_REVIEW,
        is_root=False,
    ):
        """创建一个测试用户。"""
        user = User(
            username=username,
            nickname=f"{username}昵称",
            status=user_status,
            is_root=is_root,
        )
        user.set_password("SecurePassword123!")
        user.save()

        return user

    def use_user_token(self, user):
        """在后面的请求中使用指定用户的Token。"""
        token = create_access_token(user)

        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )

    def test_root_user_can_view_pending_users(self):
        """根管理员可以查看待审核用户。"""
        pending_user = self.create_user(
            username="PendingListUser",
        )
        self.use_user_token(self.root_user)

        response = self.client.get(
            "/api/users/manage/?status=pending_review",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        user_ids = [
            item["id"]
            for item in response.data.get("results", [])
        ]

        self.assertIn(
            pending_user.pk,
            user_ids,
        )

    def test_root_user_can_approve_user(self):
        """审核通过后用户状态变成正常。"""
        pending_user = self.create_user(
            username="ApproveUser",
        )
        self.use_user_token(self.root_user)

        response = self.client.post(
            f"/api/users/manage/{pending_user.pk}/review/",
            {
                "result": "approved",
                "reason": "",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        pending_user.refresh_from_db()

        self.assertEqual(
            pending_user.status,
            User.Status.ACTIVE,
        )
        self.assertEqual(
            pending_user.reviewed_by_id,
            self.root_user.pk,
        )
        self.assertIsNotNone(
            pending_user.reviewed_at,
        )

        operation_log = OperationLog.objects.get(
            action="users.review",
            target_type="user",
            target_id=str(pending_user.pk),
        )

        self.assertEqual(
            operation_log.operator_id,
            self.root_user.pk,
        )
        self.assertEqual(
            operation_log.operator_username,
            self.root_user.username,
        )
        self.assertEqual(
            operation_log.target_name,
            pending_user.username,
        )
        self.assertEqual(
            operation_log.result,
            OperationLog.Result.SUCCESS,
        )
        self.assertEqual(
            operation_log.changes["status"],
            {
                "before": User.Status.PENDING_REVIEW,
                "after": User.Status.ACTIVE,
            },
        )

    def test_root_user_can_reject_user(self):
        """审核拒绝后保存拒绝原因。"""
        pending_user = self.create_user(
            username="RejectUser",
        )
        self.use_user_token(self.root_user)

        response = self.client.post(
            f"/api/users/manage/{pending_user.pk}/review/",
            {
                "result": "rejected",
                "reason": "申请信息不完整",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        pending_user.refresh_from_db()

        self.assertEqual(
            pending_user.status,
            User.Status.REJECTED,
        )
        self.assertEqual(
            pending_user.review_reason,
            "申请信息不完整",
        )
        self.assertEqual(
            pending_user.reviewed_by_id,
            self.root_user.pk,
        )
        self.assertIsNotNone(
            pending_user.reviewed_at,
        )

        operation_log = OperationLog.objects.get(
            action="users.review",
            target_type="user",
            target_id=str(pending_user.pk),
        )

        self.assertEqual(
            operation_log.changes["status"]["after"],
            User.Status.REJECTED,
        )
        self.assertEqual(
            operation_log.changes["review_reason"]["after"],
            "申请信息不完整",
        )

    @patch(
        "apps.users.services.review_service."
        "create_operation_log",
        side_effect=RuntimeError("日志写入失败"),
    )
    def test_review_rolls_back_when_log_write_fails(
        self,
        mocked_create_log,
    ):
        """日志写入失败时审核结果不能提交。"""
        pending_user = self.create_user(
            username="RollbackReviewUser",
        )

        with self.assertRaises(RuntimeError):
            review_user(
                user_id=pending_user.pk,
                reviewer=self.root_user,
                result="approved",
                reason="",
                audit_context={},
            )

        pending_user.refresh_from_db()

        self.assertEqual(
            pending_user.status,
            User.Status.PENDING_REVIEW,
        )
        self.assertIsNone(pending_user.reviewed_by_id)
        self.assertEqual(OperationLog.objects.count(), 0)
        mocked_create_log.assert_called_once()

    def test_normal_user_cannot_review_users(self):
        """普通用户不能查看和审核用户。"""
        pending_user = self.create_user(
            username="ProtectedUser",
        )
        self.use_user_token(self.normal_user)

        list_response = self.client.get(
            "/api/users/manage/?status=pending_review",
        )
        review_response = self.client.post(
            f"/api/users/manage/{pending_user.pk}/review/",
            {
                "result": "approved",
                "reason": "",
            },
            format="json",
        )

        self.assertEqual(
            list_response.status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            review_response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        pending_user.refresh_from_db()

        self.assertEqual(
            pending_user.status,
            User.Status.PENDING_REVIEW,
        )
