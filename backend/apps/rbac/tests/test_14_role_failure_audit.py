"""
-*- coding: utf-8 -*-
@File  : test_14_role_failure_audit.py
@Author: 61ackPink
@Time  : 2026/11/11
@Desc  : 角色管理业务失败日志测试
"""

from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.audit.models import OperationLog
from apps.rbac.models import Role
from apps.users.models import User


class RoleFailureAuditTests(TestCase):
    """角色修改和删除高风险失败日志测试。"""

    def setUp(self):
        """创建根管理员。"""
        self.client = APIClient()
        self.operator = User.objects.create(
            username="RoleFailureRoot",
            nickname="角色失败审计根管理员",
            status=User.Status.ACTIVE,
            is_root=True,
        )
        self.client.force_authenticate(self.operator)

    def test_change_system_role_code_creates_failed_log(self):
        """修改系统角色编码时应记录失败。"""
        role = Role.objects.create(
            name="系统角色",
            code="system_failure_role",
            is_system=True,
        )

        response = self.client.patch(
            f"/api/rbac/roles/{role.pk}/",
            {
                "code": "changed_system_role",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        operation_log = OperationLog.objects.get(
            action="roles.update",
            result=OperationLog.Result.FAILED,
        )
        self.assertEqual(
            operation_log.failure_code,
            "system_role_code_protected",
        )
        self.assertEqual(
            operation_log.changes["attempted"]["code"],
            "changed_system_role",
        )

    def test_delete_system_role_creates_failed_log(self):
        """删除系统角色时应记录失败。"""
        role = Role.objects.create(
            name="不可删除系统角色",
            code="system_delete_role",
            is_system=True,
        )

        response = self.client.delete(
            f"/api/rbac/roles/{role.pk}/",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        operation_log = OperationLog.objects.get(
            action="roles.delete",
            result=OperationLog.Result.FAILED,
        )
        self.assertEqual(
            operation_log.failure_code,
            "system_role_delete_protected",
        )

    def test_delete_role_in_use_creates_failed_log(self):
        """删除正在使用的角色时应记录失败。"""
        role = Role.objects.create(
            name="使用中角色",
            code="role_in_use_failure",
        )
        User.objects.create(
            username="RoleUsingUser",
            nickname="角色使用用户",
            status=User.Status.ACTIVE,
            role=role,
        )

        response = self.client.delete(
            f"/api/rbac/roles/{role.pk}/",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        operation_log = OperationLog.objects.get(
            action="roles.delete",
            result=OperationLog.Result.FAILED,
        )
        self.assertEqual(operation_log.failure_code, "role_in_use")

    def test_unchanged_role_does_not_create_failed_log(self):
        """提交相同角色信息时不记录失败日志。"""
        role = Role.objects.create(
            name="无变化角色",
            code="unchanged_failure_role",
        )

        response = self.client.patch(
            f"/api/rbac/roles/{role.pk}/",
            {
                "name": role.name,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(OperationLog.objects.exists())

    def test_missing_role_does_not_create_failed_log(self):
        """目标角色不存在时不记录普通不存在失败。"""
        response = self.client.delete("/api/rbac/roles/999999/")

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertFalse(OperationLog.objects.exists())
