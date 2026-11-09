"""
-*- coding: utf-8 -*-
@File  : test_dashboard_summary.py
@Author: 61ackPink
@Time  : 2026/11/09
@Desc  : 仪表盘汇总接口测试
"""

from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.rbac.models import Page, Permission, Role
from apps.users.models import User


class DashboardSummaryTests(TestCase):
    """仪表盘汇总数据测试。"""

    def setUp(self):
        """准备不同状态的基础数据。"""
        self.client = APIClient()
        self.user = User.objects.create(
            username="DashboardAdmin",
            nickname="仪表盘管理员",
            status=User.Status.ACTIVE,
            is_root=True,
        )
        User.objects.create(
            username="PendingUser",
            nickname="待审核用户",
            status=User.Status.PENDING_REVIEW,
        )

        role = Role.objects.create(
            name="仪表盘角色",
            code="dashboard_role",
        )
        Role.objects.create(
            name="停用角色",
            code="disabled_dashboard_role",
            is_active=False,
        )
        self.user.role = role
        self.user.save(update_fields=["role"])

        directory = Page.objects.create(
            name="仪表盘目录",
            code="dashboard_directory",
            page_type=Page.Type.DIRECTORY,
        )
        self.page = Page.objects.create(
            name="仪表盘页面",
            code="dashboard_page",
            parent=directory,
        )
        self.users_view_permission = Permission.objects.create(
            name="查看用户",
            code="users.view",
            page=self.page,
        )

        self.client.force_authenticate(self.user)

    def test_get_dashboard_summary(self):
        """登录用户可以取得正确的汇总数量。"""
        response = self.client.get("/api/dashboard/summary/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["users"]["total"], 2)
        self.assertEqual(response.data["users"]["active"], 1)
        self.assertEqual(response.data["users"]["pending"], 1)
        self.assertEqual(response.data["roles"]["total"], 2)
        self.assertEqual(response.data["roles"]["active"], 1)
        self.assertEqual(response.data["roles"]["disabled"], 1)
        self.assertEqual(response.data["roles"]["unassigned_users"], 1)
        self.assertEqual(response.data["pages"]["directories"], 1)
        self.assertEqual(response.data["pages"]["pages"], 1)
        self.assertEqual(response.data["permissions"]["unassigned"], 1)

    def test_login_is_required(self):
        """未登录不能查看仪表盘数据。"""
        response = APIClient().get("/api/dashboard/summary/")

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_normal_user_only_receives_allowed_data(self):
        """普通用户只取得自己有查看权限的统计数据。"""
        role = self.user.role
        role.pages.add(self.page)
        role.permissions.add(self.users_view_permission)
        self.user.is_root = False
        self.user.save(update_fields=["is_root"])

        response = self.client.get("/api/dashboard/summary/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIsNotNone(response.data["users"])
        self.assertIsNone(response.data["roles"])
        self.assertIsNone(response.data["pages"])
        self.assertIsNone(response.data["permissions"])
