"""
-*- coding: utf-8 -*-
@File  : test_06_rbac_permission.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : RBAC接口权限检查测试
"""

from types import SimpleNamespace
from unittest.mock import patch

from django.test import TestCase

from apps.audit.models import OperationLog
from apps.rbac.models import Page, Permission, Role
from apps.rbac.permissions import HasRBACPermission
from apps.users.models import User


class HasRBACPermissionTests(TestCase):
    """RBAC接口权限检查测试。"""

    def setUp(self):
        """准备角色、用户和权限数据。"""
        self.role = Role.objects.create(
            name="权限测试角色",
            code="permission_test_role",
        )
        self.user = User.objects.create(
            username="PermissionTestUser",
            nickname="权限测试用户",
            status=User.Status.ACTIVE,
            role=self.role,
        )
        self.page = Page.objects.create(
            name="角色管理",
            code="permission_test_page",
            page_type=Page.Type.PAGE,
        )
        self.permission = Permission.objects.create(
            name="查看角色",
            code="roles.view",
            page=self.page,
        )
        self.role.permissions.add(self.permission)

    def check_permission(
        self,
        user=None,
        method="GET",
        mapping=None,
        view_kwargs=None,
    ):
        """执行一次权限检查。"""
        request = SimpleNamespace(
            user=user or self.user,
            method=method,
            path="/api/test/",
            META={
                "REMOTE_ADDR": "127.0.0.9",
            },
        )
        view = SimpleNamespace(
            permission_map=(
                mapping
                if mapping is not None
                else {"GET": "roles.view"}
            ),
            kwargs=view_kwargs or {},
        )

        return HasRBACPermission().has_permission(
            request,
            view,
        )

    def test_root_user_bypasses_rbac_check(self):
        """根管理员不需要普通角色权限。"""
        root_user = User.objects.create(
            username="RootPermissionUser",
            nickname="根管理员",
            status=User.Status.ACTIVE,
            is_root=True,
        )

        self.assertTrue(
            self.check_permission(
                user=root_user,
                mapping={},
            )
        )

    def test_user_with_permission_is_allowed(self):
        """角色拥有启用权限时允许访问。"""
        self.assertTrue(self.check_permission())

    def test_user_with_any_configured_permission_is_allowed(self):
        """读取接口可以声明任一满足的权限集合。"""
        self.assertTrue(
            self.check_permission(
                mapping={
                    "GET": (
                        "products.view",
                        "roles.view",
                    )
                },
            )
        )

    def test_user_without_role_is_denied(self):
        """没有角色的用户不能访问。"""
        self.user.role = None
        self.user.save(update_fields=["role"])

        self.assertFalse(self.check_permission())

    def test_inactive_role_is_denied(self):
        """角色停用后不能继续提供权限。"""
        self.role.is_active = False
        self.role.save(update_fields=["is_active"])
        self.user.role = self.role

        self.assertFalse(self.check_permission())

    def test_missing_permission_is_denied(self):
        """角色没有对应权限时不能访问。"""
        self.assertFalse(
            self.check_permission(
                mapping={"GET": "roles.create"},
            )
        )

    def test_inactive_permission_is_denied(self):
        """权限停用后不能继续使用。"""
        self.permission.is_active = False
        self.permission.save(update_fields=["is_active"])

        self.assertFalse(self.check_permission())

    def test_inactive_permission_page_is_denied(self):
        """权限所属页面停用后不能继续使用。"""
        self.page.is_active = False
        self.page.save(update_fields=["is_active"])

        self.assertFalse(self.check_permission())

    def test_missing_view_permission_config_is_denied(self):
        """接口没有配置权限编码时默认拒绝访问。"""
        self.assertFalse(
            self.check_permission(mapping={})
        )

    def test_high_risk_write_denial_creates_log(self):
        """高风险写操作被拒绝时应记录失败日志。"""
        self.assertFalse(
            self.check_permission(
                method="DELETE",
                mapping={"DELETE": "roles.delete"},
                view_kwargs={"role_id": 88},
            )
        )

        operation_log = OperationLog.objects.get(
            action="roles.delete",
            result=OperationLog.Result.FAILED,
        )
        self.assertEqual(
            operation_log.failure_code,
            "rbac_permission_denied",
        )
        self.assertEqual(operation_log.target_type, "role")
        self.assertEqual(operation_log.target_id, "88")
        self.assertEqual(operation_log.ip_address, "127.0.0.9")

    def test_high_risk_denial_audits_any_candidate_regardless_of_order(self):
        """任一权限接口被拒绝时，高风险权限的位置不影响审计。"""
        permission_orders = [
            ("products.view", "roles.delete"),
            ("roles.delete", "products.view"),
        ]
        for permission_codes in permission_orders:
            with self.subTest(permission_codes=permission_codes):
                log_count = OperationLog.objects.count()
                self.assertFalse(
                    self.check_permission(
                        method="DELETE",
                        mapping={"DELETE": permission_codes},
                        view_kwargs={"role_id": 88},
                    )
                )
                self.assertEqual(OperationLog.objects.count(), log_count + 1)
                operation_log = OperationLog.objects.latest("id")
                self.assertEqual(operation_log.action, "roles.delete")
                self.assertEqual(operation_log.target_id, "88")

    def test_high_risk_denial_without_role_creates_log(self):
        """未分配角色的已登录用户尝试高风险操作也应记录。"""
        self.user.role = None
        self.user.save(update_fields=["role"])

        self.assertFalse(
            self.check_permission(
                method="DELETE",
                mapping={"DELETE": "users.delete"},
                view_kwargs={"user_id": 99},
            )
        )

        operation_log = OperationLog.objects.get(
            action="users.delete",
        )
        self.assertEqual(
            operation_log.failure_message,
            "当前用户还没有分配角色。",
        )

    def test_read_denial_does_not_create_log(self):
        """普通读取权限拒绝不应产生操作日志。"""
        self.user.role = None
        self.user.save(update_fields=["role"])

        self.assertFalse(self.check_permission())
        self.assertFalse(OperationLog.objects.exists())

    @patch(
        "apps.rbac.permissions.rbac_permission.create_operation_log",
        side_effect=RuntimeError("日志写入失败"),
    )
    @patch("apps.rbac.permissions.rbac_permission.logger.exception")
    def test_log_failure_does_not_change_denial_result(
        self,
        mocked_logger,
        mocked_create_log,
    ):
        """审计写入失败时接口仍应按原规则拒绝。"""
        self.assertFalse(
            self.check_permission(
                method="DELETE",
                mapping={"DELETE": "roles.delete"},
                view_kwargs={"role_id": 88},
            )
        )
        mocked_create_log.assert_called_once()
        mocked_logger.assert_called_once()
