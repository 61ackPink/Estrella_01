"""
-*- coding: utf-8 -*-
@File  : test_06_rbac_permission.py
@Author: 61ackPink
@Time  : 2026/11/04
@Desc  : RBAC接口权限检查测试
"""

from types import SimpleNamespace

from django.test import TestCase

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

    def check_permission(self, user=None, method="GET", mapping=None):
        """执行一次权限检查。"""
        request = SimpleNamespace(
            user=user or self.user,
            method=method,
        )
        view = SimpleNamespace(
            permission_map=(
                mapping
                if mapping is not None
                else {"GET": "roles.view"}
            ),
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
