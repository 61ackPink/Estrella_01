"""
-*- coding: utf-8 -*-
@File  : test_13_permission_audit.py
@Author: 61ackPink
@Time  : 2026/11/11
@Desc  : 操作权限管理日志测试
"""

from unittest.mock import patch

from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.audit.models import OperationLog
from apps.rbac.models import Page, Permission
from apps.rbac.services import (
    create_permission,
    delete_permission,
    update_permission,
)
from apps.users.models import User


class PermissionAuditTests(TestCase):
    """操作权限创建、修改和删除日志测试。"""

    def setUp(self):
        """创建根管理员和两个普通页面。"""
        self.client = APIClient()
        self.operator = User.objects.create(
            username="PermissionAuditRoot",
            nickname="权限审计根管理员",
            status=User.Status.ACTIVE,
            is_root=True,
        )
        self.old_page = Page.objects.create(
            name="用户管理",
            code="permission_audit_user",
            component_key="user-management",
        )
        self.new_page = Page.objects.create(
            name="角色管理",
            code="permission_audit_role",
            component_key="role-management",
        )
        self.client.force_authenticate(self.operator)

    def test_create_permission_creates_log(self):
        """创建操作权限时应记录权限和所属页面快照。"""
        response = self.client.post(
            "/api/rbac/permissions/",
            {
                "name": "查看用户",
                "code": "audit_users.view",
                "page_id": self.old_page.pk,
                "description": "查看用户列表",
            },
            format="json",
            REMOTE_ADDR="127.0.0.7",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        permission = Permission.objects.get(code="audit_users.view")
        operation_log = OperationLog.objects.get(
            action="permissions.create",
        )
        self.assertEqual(operation_log.target_id, str(permission.pk))
        self.assertEqual(
            operation_log.changes["permission"]["after"]["page"][
                "code"
            ],
            self.old_page.code,
        )
        self.assertEqual(operation_log.ip_address, "127.0.0.7")

    def test_update_permission_records_changed_fields(self):
        """修改操作权限时应记录名称、页面和状态变化。"""
        permission = Permission.objects.create(
            name="旧权限",
            code="audit_permission.update",
            page=self.old_page,
        )

        response = self.client.patch(
            f"/api/rbac/permissions/{permission.pk}/",
            {
                "name": "新权限",
                "page_id": self.new_page.pk,
                "is_active": False,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        operation_log = OperationLog.objects.get(
            action="permissions.update",
        )
        self.assertEqual(
            operation_log.changes["name"],
            {
                "before": "旧权限",
                "after": "新权限",
            },
        )
        self.assertEqual(
            operation_log.changes["page"]["before"]["code"],
            self.old_page.code,
        )
        self.assertEqual(
            operation_log.changes["page"]["after"]["code"],
            self.new_page.code,
        )
        self.assertFalse(operation_log.changes["is_active"]["after"])

    def test_delete_permission_keeps_snapshot(self):
        """删除操作权限后仍应保留权限快照。"""
        permission = Permission.objects.create(
            name="待删除权限",
            code="audit_permission.delete",
            page=self.old_page,
        )
        permission_id = permission.pk

        response = self.client.delete(
            f"/api/rbac/permissions/{permission_id}/",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(
            Permission.objects.filter(pk=permission_id).exists(),
        )
        operation_log = OperationLog.objects.get(
            action="permissions.delete",
        )
        self.assertEqual(operation_log.target_id, str(permission_id))
        self.assertEqual(
            operation_log.changes["permission"]["before"]["code"],
            "audit_permission.delete",
        )

    @patch(
        "apps.rbac.services.permission_service.create_operation_log",
        side_effect=RuntimeError("日志写入失败"),
    )
    def test_create_rolls_back_when_log_fails(
        self,
        mocked_create_log,
    ):
        """日志失败时不能创建操作权限。"""
        with self.assertRaises(RuntimeError):
            create_permission(
                name="回滚创建权限",
                code="audit_rollback.create",
                operator=self.operator,
            )

        self.assertFalse(
            Permission.objects.filter(code="audit_rollback.create").exists(),
        )
        mocked_create_log.assert_called_once()

    @patch(
        "apps.rbac.services.permission_service.create_operation_log",
        side_effect=RuntimeError("日志写入失败"),
    )
    def test_update_rolls_back_when_log_fails(
        self,
        mocked_create_log,
    ):
        """日志失败时不能修改操作权限。"""
        permission = Permission.objects.create(
            name="回滚修改权限",
            code="audit_rollback.update",
        )

        with self.assertRaises(RuntimeError):
            update_permission(
                permission_id=permission.pk,
                operator=self.operator,
                name="不应保存的新名称",
            )

        permission.refresh_from_db()
        self.assertEqual(permission.name, "回滚修改权限")
        mocked_create_log.assert_called_once()

    @patch(
        "apps.rbac.services.permission_service.create_operation_log",
        side_effect=RuntimeError("日志写入失败"),
    )
    def test_delete_rolls_back_when_log_fails(
        self,
        mocked_create_log,
    ):
        """日志失败时不能删除操作权限。"""
        permission = Permission.objects.create(
            name="回滚删除权限",
            code="audit_rollback.delete",
        )
        permission_id = permission.pk

        with self.assertRaises(RuntimeError):
            delete_permission(
                permission_id=permission_id,
                operator=self.operator,
            )

        self.assertTrue(
            Permission.objects.filter(pk=permission_id).exists(),
        )
        mocked_create_log.assert_called_once()
