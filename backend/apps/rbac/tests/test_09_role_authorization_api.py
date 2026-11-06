"""
-*- coding: utf-8 -*-
@File  : test_09_role_authorization_api.py
@Author: 61ackPink
@Time  : 2026/11/06
@Desc  : 角色授权接口测试
"""

from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.rbac.models import Page, Permission, Role
from apps.users.models import User


class RoleAuthorizationApiTests(TestCase):
    """角色授权接口返回内容和权限检查测试。"""

    def setUp(self):
        """准备只有角色授权权限的操作人。"""
        self.client = APIClient()

        self.system_directory = Page.objects.create(
            name="系统管理",
            code="authorization_system",
            page_type=Page.Type.DIRECTORY,
        )
        self.role_page = Page.objects.create(
            name="角色管理",
            code="authorization_role",
            parent=self.system_directory,
        )
        self.user_page = Page.objects.create(
            name="用户管理",
            code="authorization_user",
            parent=self.system_directory,
        )

        self.authorize_permission = Permission.objects.create(
            name="配置角色授权",
            code="roles.authorize",
            page=self.role_page,
        )
        self.user_view_permission = Permission.objects.create(
            name="查看用户",
            code="authorization.user_view",
            page=self.user_page,
        )

        self.operator_role = Role.objects.create(
            name="授权管理员",
            code="authorization_admin",
        )
        self.operator_role.pages.add(
            self.system_directory,
            self.role_page,
        )
        self.operator_role.permissions.add(
            self.authorize_permission,
        )

        self.operator = User.objects.create(
            username="AuthorizationAdmin",
            nickname="授权管理员",
            status=User.Status.ACTIVE,
            role=self.operator_role,
        )
        self.target_role = Role.objects.create(
            name="被授权角色",
            code="authorization_target",
        )
        self.target_role.pages.add(
            self.system_directory,
            self.user_page,
        )
        self.target_role.permissions.add(
            self.user_view_permission,
        )

        self.client.force_authenticate(self.operator)

    def test_authorization_permission_returns_all_required_data(self):
        """只有角色授权权限也能取得授权弹窗所需数据。"""
        response = self.client.get(
            f"/api/rbac/roles/{self.target_role.pk}/authorization/",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        data = response.data

        self.assertEqual(data["role_id"], self.target_role.pk)
        self.assertIn(self.user_page.pk, data["page_ids"])
        self.assertIn(
            self.user_view_permission.pk,
            data["permission_ids"],
        )

        available_page_ids = {
            child["id"]
            for root in data["available_pages"]
            for child in root["children"]
        }
        available_permission_codes = {
            permission["code"]
            for permission in data["available_permissions"]
        }

        self.assertIn(self.role_page.pk, available_page_ids)
        self.assertIn(self.user_page.pk, available_page_ids)
        self.assertIn(
            self.authorize_permission.code,
            available_permission_codes,
        )
        self.assertIn(
            self.user_view_permission.code,
            available_permission_codes,
        )

        permission_data = next(
            permission
            for permission in data["available_permissions"]
            if permission["id"] == self.user_view_permission.pk
        )
        self.assertEqual(
            permission_data["page_id"],
            self.user_page.pk,
        )
        self.assertEqual(
            permission_data["page_name"],
            self.user_page.name,
        )
