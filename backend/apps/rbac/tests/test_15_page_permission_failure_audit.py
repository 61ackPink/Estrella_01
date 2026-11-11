"""
-*- coding: utf-8 -*-
@File  : test_15_page_permission_failure_audit.py
@Author: 61ackPink
@Time  : 2026/11/11
@Desc  : 页面和操作权限管理业务失败日志测试
"""

from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.audit.models import OperationLog
from apps.rbac.models import (
    Page,
    Permission,
    Role,
    RolePage,
    RolePermission,
)
from apps.users.models import User


class PagePermissionFailureAuditTests(TestCase):
    """页面和操作权限高风险业务失败日志测试。"""

    def setUp(self):
        """创建根管理员。"""
        self.client = APIClient()
        self.operator = User.objects.create(
            username="RBACFailureRoot",
            nickname="页面权限失败审计根管理员",
            status=User.Status.ACTIVE,
            is_root=True,
        )
        self.client.force_authenticate(self.operator)

    def test_delete_page_with_child_creates_failed_log(self):
        """删除包含下级页面的目录时应记录失败。"""
        parent = Page.objects.create(
            name="父目录",
            code="failure_parent_directory",
            page_type=Page.Type.DIRECTORY,
        )
        Page.objects.create(
            name="下级页面",
            code="failure_child_page",
            parent=parent,
            component_key="failure-child-page",
        )

        response = self.client.delete(f"/api/rbac/pages/{parent.pk}/")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        operation_log = OperationLog.objects.get(action="pages.delete")
        self.assertEqual(operation_log.result, OperationLog.Result.FAILED)
        self.assertEqual(operation_log.failure_code, "page_has_children")

    def test_delete_page_in_use_creates_failed_log(self):
        """删除已分配给角色的页面时应记录失败。"""
        page = Page.objects.create(
            name="使用中页面",
            code="failure_page_in_use",
            component_key="failure-page-in-use",
        )
        role = Role.objects.create(name="页面角色", code="failure_page_role")
        RolePage.objects.create(role=role, page=page)

        response = self.client.delete(f"/api/rbac/pages/{page.pk}/")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            OperationLog.objects.get(action="pages.delete").failure_code,
            "page_in_use_by_role",
        )

    def test_change_system_permission_code_creates_failed_log(self):
        """修改系统权限编码时应记录失败。"""
        permission = Permission.objects.create(
            name="系统权限",
            code="failure_system.view",
            is_system=True,
        )

        response = self.client.patch(
            f"/api/rbac/permissions/{permission.pk}/",
            {"code": "failure_system.changed"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        operation_log = OperationLog.objects.get(action="permissions.update")
        self.assertEqual(
            operation_log.failure_code,
            "system_permission_code_protected",
        )
        self.assertEqual(
            operation_log.changes["attempted"]["code"],
            "failure_system.changed",
        )

    def test_delete_system_permission_creates_failed_log(self):
        """删除系统权限时应记录失败。"""
        permission = Permission.objects.create(
            name="不可删除系统权限",
            code="failure_system.delete",
            is_system=True,
        )

        response = self.client.delete(
            f"/api/rbac/permissions/{permission.pk}/"
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            OperationLog.objects.get(action="permissions.delete").failure_code,
            "system_permission_delete_protected",
        )

    def test_delete_permission_in_use_creates_failed_log(self):
        """删除已分配给角色的权限时应记录失败。"""
        permission = Permission.objects.create(
            name="使用中权限",
            code="failure_permission.use",
        )
        role = Role.objects.create(
            name="权限角色",
            code="failure_permission_role",
        )
        RolePermission.objects.create(role=role, permission=permission)

        response = self.client.delete(
            f"/api/rbac/permissions/{permission.pk}/"
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            OperationLog.objects.get(action="permissions.delete").failure_code,
            "permission_in_use_by_role",
        )

    def test_ordinary_failures_do_not_create_logs(self):
        """普通无变化和目标不存在失败不记录日志。"""
        permission = Permission.objects.create(
            name="普通权限",
            code="failure_ordinary.view",
        )

        unchanged_response = self.client.patch(
            f"/api/rbac/permissions/{permission.pk}/",
            {"name": permission.name},
            format="json",
        )
        missing_response = self.client.delete(
            "/api/rbac/pages/999999/"
        )

        self.assertEqual(
            unchanged_response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(missing_response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertFalse(OperationLog.objects.exists())
