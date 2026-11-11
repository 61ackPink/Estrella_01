"""
-*- coding: utf-8 -*-
@File  : test_11_role_audit.py
@Author: 61ackPink
@Time  : 2026/11/11
@Desc  : 角色管理操作日志测试
"""

from unittest.mock import patch

from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.audit.models import OperationLog
from apps.rbac.models import Role
from apps.rbac.services import (
    create_role,
    delete_role,
    update_role,
)
from apps.users.models import User


class RoleAuditTests(TestCase):
    """角色创建、修改和删除操作日志测试。"""

    def setUp(self):
        """创建根管理员。"""
        self.client = APIClient()
        self.operator = User.objects.create(
            username="RoleAuditRoot",
            nickname="角色审计根管理员",
            status=User.Status.ACTIVE,
            is_root=True,
        )
        self.client.force_authenticate(self.operator)

    def test_create_role_creates_log(self):
        """创建角色时应记录角色快照和请求信息。"""
        response = self.client.post(
            "/api/rbac/roles/",
            {
                "name": "仓库管理员",
                "code": "warehouse_admin",
                "description": "管理仓库数据",
            },
            format="json",
            REMOTE_ADDR="127.0.0.5",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        role = Role.objects.get(code="warehouse_admin")
        operation_log = OperationLog.objects.get(
            action="roles.create",
        )
        self.assertEqual(operation_log.operator_id, self.operator.pk)
        self.assertEqual(operation_log.target_id, str(role.pk))
        self.assertEqual(
            operation_log.changes["role"]["after"]["code"],
            role.code,
        )
        self.assertEqual(operation_log.ip_address, "127.0.0.5")

    def test_update_role_records_changed_fields(self):
        """修改角色时只记录发生变化的字段。"""
        role = Role.objects.create(
            name="旧角色",
            code="old_role",
            description="旧说明",
        )

        response = self.client.patch(
            f"/api/rbac/roles/{role.pk}/",
            {
                "name": "新角色",
                "is_active": False,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        operation_log = OperationLog.objects.get(
            action="roles.update",
        )
        self.assertEqual(
            operation_log.changes,
            {
                "name": {
                    "before": "旧角色",
                    "after": "新角色",
                },
                "is_active": {
                    "before": True,
                    "after": False,
                },
            },
        )
        self.assertEqual(operation_log.target_name, "新角色")

    def test_delete_role_keeps_snapshot(self):
        """删除角色后仍应保留角色快照。"""
        role = Role.objects.create(
            name="待删除角色",
            code="deletable_role",
            description="删除前快照",
        )
        role_id = role.pk

        response = self.client.delete(
            f"/api/rbac/roles/{role_id}/",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(Role.objects.filter(pk=role_id).exists())
        operation_log = OperationLog.objects.get(
            action="roles.delete",
        )
        self.assertEqual(operation_log.target_id, str(role_id))
        self.assertEqual(
            operation_log.changes["role"]["before"]["code"],
            "deletable_role",
        )

    @patch(
        "apps.rbac.services.role_service.create_operation_log",
        side_effect=RuntimeError("日志写入失败"),
    )
    def test_create_rolls_back_when_log_fails(
        self,
        mocked_create_log,
    ):
        """日志失败时不能创建角色。"""
        with self.assertRaises(RuntimeError):
            create_role(
                name="回滚创建角色",
                code="rollback_create_role",
                operator=self.operator,
            )

        self.assertFalse(
            Role.objects.filter(code="rollback_create_role").exists(),
        )
        mocked_create_log.assert_called_once()

    @patch(
        "apps.rbac.services.role_service.create_operation_log",
        side_effect=RuntimeError("日志写入失败"),
    )
    def test_update_rolls_back_when_log_fails(
        self,
        mocked_create_log,
    ):
        """日志失败时不能修改角色。"""
        role = Role.objects.create(
            name="回滚修改角色",
            code="rollback_update_role",
        )

        with self.assertRaises(RuntimeError):
            update_role(
                role_id=role.pk,
                operator=self.operator,
                name="不应保存的新名称",
            )

        role.refresh_from_db()
        self.assertEqual(role.name, "回滚修改角色")
        mocked_create_log.assert_called_once()

    @patch(
        "apps.rbac.services.role_service.create_operation_log",
        side_effect=RuntimeError("日志写入失败"),
    )
    def test_delete_rolls_back_when_log_fails(
        self,
        mocked_create_log,
    ):
        """日志失败时不能删除角色。"""
        role = Role.objects.create(
            name="回滚删除角色",
            code="rollback_delete_role",
        )
        role_id = role.pk

        with self.assertRaises(RuntimeError):
            delete_role(
                role_id=role_id,
                operator=self.operator,
            )

        self.assertTrue(Role.objects.filter(pk=role_id).exists())
        mocked_create_log.assert_called_once()
