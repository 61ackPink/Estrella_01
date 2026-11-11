"""
-*- coding: utf-8 -*-
@File  : test_11_user_manage.py
@Author: 61ackPink
@Time  : 2026/10/26
@Desc  : 用户状态管理测试
"""

from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase, override_settings
from rest_framework import status
from rest_framework.test import APIClient

from apps.audit.models import OperationLog
from apps.rbac.models import Role
from apps.users.models import User
from apps.users.services import (
    create_access_token,
    update_managed_user,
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
class UserManageTests(TestCase):
    """用户状态管理测试。"""

    def setUp(self):
        """创建根管理员和普通用户。"""
        self.client = APIClient()

        self.root_user = self.create_user(
            username="ManageRoot",
            user_status=User.Status.ACTIVE,
            is_root=True,
        )
        self.normal_user = self.create_user(
            username="ManageNormal",
            user_status=User.Status.ACTIVE,
        )

    def create_user(
        self,
        *,
        username,
        user_status,
        is_root=False,
    ):
        """创建测试用户。"""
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
        """在请求中使用指定用户的Token。"""
        token = create_access_token(user)

        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )

    def test_root_user_can_disable_user(self):
        """根管理员可以停用正常用户。"""
        target_user = self.create_user(
            username="DisableUser",
            user_status=User.Status.ACTIVE,
        )
        old_token_version = target_user.token_version
        self.use_user_token(self.root_user)

        response = self.client.patch(
            f"/api/users/manage/{target_user.pk}/",
            {
                "status": "disabled",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        target_user.refresh_from_db()

        self.assertEqual(
            target_user.status,
            User.Status.DISABLED,
        )
        self.assertEqual(
            target_user.token_version,
            old_token_version + 1,
        )

        operation_log = OperationLog.objects.get(
            action="users.update",
            target_type="user",
            target_id=str(target_user.pk),
        )
        self.assertEqual(
            operation_log.operator_id,
            self.root_user.pk,
        )
        self.assertEqual(
            operation_log.changes["status"],
            {
                "before": User.Status.ACTIVE,
                "after": User.Status.DISABLED,
            },
        )

    def test_root_user_can_restore_user(self):
        """根管理员可以恢复已停用用户。"""
        target_user = self.create_user(
            username="RestoreUser",
            user_status=User.Status.DISABLED,
        )
        token_version = target_user.token_version
        self.use_user_token(self.root_user)

        response = self.client.patch(
            f"/api/users/manage/{target_user.pk}/",
            {
                "status": "active",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        target_user.refresh_from_db()

        self.assertEqual(
            target_user.status,
            User.Status.ACTIVE,
        )
        self.assertEqual(
            target_user.token_version,
            token_version,
        )

    def test_root_user_can_change_status_and_role_together(self):
        """一次修改状态和角色时应记录两项变化。"""
        old_role = Role.objects.create(
            name="普通员工",
            code="manage_employee",
        )
        new_role = Role.objects.create(
            name="仓库管理员",
            code="manage_warehouse_admin",
        )
        target_user = self.create_user(
            username="StatusRoleUser",
            user_status=User.Status.ACTIVE,
        )
        target_user.role = old_role
        target_user.save(update_fields=["role"])
        self.use_user_token(self.root_user)

        response = self.client.patch(
            f"/api/users/manage/{target_user.pk}/",
            {
                "status": "disabled",
                "role_id": new_role.pk,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        target_user.refresh_from_db()
        self.assertEqual(target_user.role_id, new_role.pk)

        operation_log = OperationLog.objects.get(
            action="users.update",
            target_id=str(target_user.pk),
        )
        self.assertEqual(
            operation_log.changes["status"]["after"],
            User.Status.DISABLED,
        )
        self.assertEqual(
            operation_log.changes["role"]["before"],
            {
                "id": old_role.pk,
                "name": old_role.name,
                "code": old_role.code,
            },
        )
        self.assertEqual(
            operation_log.changes["role"]["after"],
            {
                "id": new_role.pk,
                "name": new_role.name,
                "code": new_role.code,
            },
        )

    def test_root_user_can_remove_role(self):
        """取消用户角色时应记录旧角色和空的新角色。"""
        role = Role.objects.create(
            name="待取消角色",
            code="manage_removable_role",
        )
        target_user = self.create_user(
            username="RemoveRoleUser",
            user_status=User.Status.ACTIVE,
        )
        target_user.role = role
        target_user.save(update_fields=["role"])
        self.use_user_token(self.root_user)

        response = self.client.patch(
            f"/api/users/manage/{target_user.pk}/",
            {
                "role_id": None,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        target_user.refresh_from_db()
        self.assertIsNone(target_user.role_id)

        operation_log = OperationLog.objects.get(
            action="users.update",
            target_id=str(target_user.pk),
        )
        self.assertEqual(
            operation_log.changes["role"]["before"]["id"],
            role.pk,
        )
        self.assertIsNone(
            operation_log.changes["role"]["after"],
        )

    @patch(
        "apps.users.services.user_manage_service."
        "create_operation_log",
        side_effect=RuntimeError("日志写入失败"),
    )
    def test_update_rolls_back_when_log_write_fails(
        self,
        mocked_create_log,
    ):
        """日志写入失败时用户修改不能提交。"""
        target_user = self.create_user(
            username="RollbackManageUser",
            user_status=User.Status.ACTIVE,
        )
        old_token_version = target_user.token_version

        with self.assertRaises(RuntimeError):
            update_managed_user(
                user_id=target_user.pk,
                operator=self.root_user,
                status=User.Status.DISABLED,
                audit_context={},
            )

        target_user.refresh_from_db()
        self.assertEqual(target_user.status, User.Status.ACTIVE)
        self.assertEqual(
            target_user.token_version,
            old_token_version,
        )
        self.assertEqual(OperationLog.objects.count(), 0)
        mocked_create_log.assert_called_once()

    def test_pending_user_cannot_skip_review(self):
        """待审核用户不能直接改成正常状态。"""
        target_user = self.create_user(
            username="PendingManageUser",
            user_status=User.Status.PENDING_REVIEW,
        )
        self.use_user_token(self.root_user)

        response = self.client.patch(
            f"/api/users/manage/{target_user.pk}/",
            {
                "status": "active",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        target_user.refresh_from_db()

        self.assertEqual(
            target_user.status,
            User.Status.PENDING_REVIEW,
        )

    def test_root_user_status_cannot_be_changed(self):
        """不能通过接口修改根管理员状态。"""
        another_root = self.create_user(
            username="ProtectedRoot",
            user_status=User.Status.ACTIVE,
            is_root=True,
        )
        self.use_user_token(self.root_user)

        response = self.client.patch(
            f"/api/users/manage/{another_root.pk}/",
            {
                "status": "disabled",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        another_root.refresh_from_db()

        self.assertEqual(
            another_root.status,
            User.Status.ACTIVE,
        )

    def test_normal_user_cannot_change_user_status(self):
        """普通用户不能修改其他用户状态。"""
        target_user = self.create_user(
            username="PermissionTarget",
            user_status=User.Status.ACTIVE,
        )
        self.use_user_token(self.normal_user)

        response = self.client.patch(
            f"/api/users/manage/{target_user.pk}/",
            {
                "status": "disabled",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        target_user.refresh_from_db()

        self.assertEqual(
            target_user.status,
            User.Status.ACTIVE,
        )
