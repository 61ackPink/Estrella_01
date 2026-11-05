"""
-*- coding: utf-8 -*-
@File  : test_07_user_access.py
@Author: 61ackPink
@Time  : 2026/11/05
@Desc  : 当前用户页面和操作权限测试
"""

from django.test import TestCase

from apps.rbac.models import Page, Permission, Role
from apps.rbac.services import get_user_access_data
from apps.users.models import User


class UserAccessTests(TestCase):
    """当前用户页面和操作权限测试。"""

    def setUp(self):
        """准备页面、权限、角色和用户。"""
        self.role = Role.objects.create(
            name="普通员工",
            code="user_access_employee",
        )
        self.user = User.objects.create(
            username="UserAccessEmployee",
            nickname="普通员工",
            status=User.Status.ACTIVE,
            role=self.role,
        )

        self.directory = Page.objects.create(
            name="系统管理",
            code="user_access_system",
            page_type=Page.Type.DIRECTORY,
        )
        self.visible_page = Page.objects.create(
            name="用户管理",
            code="user_access_users",
            parent=self.directory,
        )
        self.hidden_page = Page.objects.create(
            name="隐藏页面",
            code="user_access_hidden",
            is_visible=False,
        )
        self.inactive_page = Page.objects.create(
            name="停用页面",
            code="user_access_inactive",
            is_active=False,
        )

        self.visible_permission = Permission.objects.create(
            name="查看用户",
            code="user_access.view",
            page=self.visible_page,
        )
        self.hidden_page_permission = Permission.objects.create(
            name="隐藏页面操作",
            code="user_access.hidden",
            page=self.hidden_page,
        )
        self.inactive_page_permission = Permission.objects.create(
            name="停用页面操作",
            code="user_access.inactive_page",
            page=self.inactive_page,
        )
        self.inactive_permission = Permission.objects.create(
            name="停用权限",
            code="user_access.inactive_permission",
            is_active=False,
        )
        self.backend_permission = Permission.objects.create(
            name="后台操作",
            code="user_access.backend",
        )

        self.role.pages.add(
            self.directory,
            self.visible_page,
            self.hidden_page,
            self.inactive_page,
        )
        self.role.permissions.add(
            self.visible_permission,
            self.hidden_page_permission,
            self.inactive_page_permission,
            self.inactive_permission,
            self.backend_permission,
        )

    def get_tree_page_ids(self, pages):
        """递归取得页面树中的页面编号。"""
        page_ids = []

        for page in pages:
            page_ids.append(page["id"])
            page_ids.extend(
                self.get_tree_page_ids(page["children"])
            )

        return page_ids

    def test_normal_user_receives_role_access(self):
        """普通用户只取得角色有效的页面和权限。"""
        data = get_user_access_data(self.user)
        page_ids = self.get_tree_page_ids(data["pages"])

        self.assertIn(self.directory.pk, page_ids)
        self.assertIn(self.visible_page.pk, page_ids)
        self.assertNotIn(self.hidden_page.pk, page_ids)
        self.assertNotIn(self.inactive_page.pk, page_ids)

        self.assertIn(
            self.visible_permission.code,
            data["permission_codes"],
        )
        self.assertIn(
            self.hidden_page_permission.code,
            data["permission_codes"],
        )
        self.assertIn(
            self.backend_permission.code,
            data["permission_codes"],
        )
        self.assertNotIn(
            self.inactive_page_permission.code,
            data["permission_codes"],
        )
        self.assertNotIn(
            self.inactive_permission.code,
            data["permission_codes"],
        )

    def test_root_user_receives_all_valid_access(self):
        """根管理员取得全部有效页面和权限。"""
        root_user = User.objects.create(
            username="UserAccessRoot",
            nickname="根管理员",
            status=User.Status.ACTIVE,
            is_root=True,
        )

        data = get_user_access_data(root_user)
        page_ids = self.get_tree_page_ids(data["pages"])

        self.assertIn(self.visible_page.pk, page_ids)
        self.assertNotIn(self.hidden_page.pk, page_ids)
        self.assertNotIn(self.inactive_page.pk, page_ids)
        self.assertIn(
            self.hidden_page_permission.code,
            data["permission_codes"],
        )

    def test_user_without_role_receives_empty_access(self):
        """没有角色的用户取得空权限数据。"""
        self.user.role = None
        self.user.save(update_fields=["role"])

        data = get_user_access_data(self.user)

        self.assertEqual(data["pages"], [])
        self.assertEqual(data["permission_codes"], [])

    def test_inactive_role_receives_empty_access(self):
        """角色停用后不再返回页面和权限。"""
        self.role.is_active = False
        self.role.save(update_fields=["is_active"])
        self.user.role = self.role

        data = get_user_access_data(self.user)

        self.assertEqual(data["pages"], [])
        self.assertEqual(data["permission_codes"], [])
