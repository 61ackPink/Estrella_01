"""
-*- coding: utf-8 -*-
@File  : test_08_init_permissions.py
@Author: 61ackPink
@Time  : 2026/11/06
@Desc  : 系统权限页面关联测试
"""

from io import StringIO

from django.core.management import CommandError, call_command
from django.test import TestCase

from apps.rbac.models import Page, Permission


class InitPermissionsTests(TestCase):
    """系统权限初始化测试。"""

    def create_page(self, *, name, code, page_type=Page.Type.PAGE):
        """创建初始化命令需要的页面。"""
        return Page.objects.create(
            name=name,
            code=code,
            page_type=page_type,
        )

    def create_required_pages(self):
        """创建系统权限需要关联的页面。"""
        return {
            "system_user": self.create_page(
                name="用户管理",
                code="system_user",
            ),
            "system_role": self.create_page(
                name="角色管理",
                code="system_role",
            ),
            "system_page": self.create_page(
                name="页面管理",
                code="system_page",
            ),
            "system_permission": self.create_page(
                name="操作权限管理",
                code="system_permission",
            ),
        }

    def test_permissions_are_linked_by_page_code(self):
        """系统权限应关联到指定编码的页面。"""
        pages = self.create_required_pages()

        call_command(
            "init_rbac_permissions",
            stdout=StringIO(),
        )

        expected_page_codes = {
            "users.view": "system_user",
            "users.review": "system_user",
            "users.update": "system_user",
            "users.delete": "system_user",
            "roles.view": "system_role",
            "roles.authorize": "system_role",
            "permissions.view": "system_permission",
            "permissions.delete": "system_permission",
            "pages.view": "system_page",
            "pages.delete": "system_page",
        }

        for permission_code, page_code in expected_page_codes.items():
            with self.subTest(permission_code=permission_code):
                permission = Permission.objects.get(
                    code=permission_code,
                )
                self.assertEqual(
                    permission.page_id,
                    pages[page_code].pk,
                )

    def test_directory_cannot_be_used_as_permission_page(self):
        """操作权限不能关联目录。"""
        self.create_required_pages()
        Page.objects.filter(code="system_role").update(
            page_type=Page.Type.DIRECTORY,
        )

        with self.assertRaisesMessage(
            CommandError,
            "这些编码对应的不是普通页面：system_role。",
        ):
            call_command(
                "init_rbac_permissions",
                stdout=StringIO(),
            )

        self.assertFalse(Permission.objects.exists())

    def test_missing_page_stops_permission_initialization(self):
        """缺少页面时不应写入一部分权限。"""
        self.create_page(
            name="用户管理",
            code="system_user",
        )
        self.create_page(
            name="角色管理",
            code="system_role",
        )
        self.create_page(
            name="操作权限管理",
            code="system_permission",
        )

        with self.assertRaisesMessage(
            CommandError,
            "找不到页面：system_page。请先创建这些页面。",
        ):
            call_command(
                "init_rbac_permissions",
                stdout=StringIO(),
            )

        self.assertFalse(Permission.objects.exists())
