"""
-*- coding: utf-8 -*-
@File  : test_10_page_component_api.py
@Author: 61ackPink
@Time  : 2026/11/09
@Desc  : 页面前端组件标识接口测试
"""

from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.rbac.models import Page
from apps.users.models import User


class PageComponentApiTests(TestCase):
    """页面接口前端组件标识测试。"""

    def setUp(self):
        """准备根管理员和页面数据。"""
        self.client = APIClient()
        root_user = User.objects.create(
            username="PageComponentRoot",
            nickname="页面组件管理员",
            status=User.Status.ACTIVE,
            is_root=True,
        )
        self.directory = Page.objects.create(
            name="系统管理",
            code="component_system",
            page_type=Page.Type.DIRECTORY,
        )
        self.page = Page.objects.create(
            name="用户管理",
            code="component_user",
            parent=self.directory,
            component_key="user-management",
        )
        self.client.force_authenticate(root_user)

    def test_page_endpoints_return_component_key(self):
        """页面列表、树和详情都返回组件标识。"""
        list_response = self.client.get("/api/rbac/pages/")
        tree_response = self.client.get("/api/rbac/pages/tree/")
        detail_response = self.client.get(
            f"/api/rbac/pages/{self.page.pk}/",
        )

        page_data = next(
            item
            for item in list_response.data["results"]
            if item["id"] == self.page.pk
        )
        tree_page_data = tree_response.data[0]["children"][0]

        self.assertEqual(
            page_data["component_key"],
            "user-management",
        )
        self.assertEqual(
            tree_page_data["component_key"],
            "user-management",
        )
        self.assertEqual(
            detail_response.data["component_key"],
            "user-management",
        )
        self.assertIsNone(
            tree_response.data[0]["component_key"],
        )

    def test_page_requires_component_key(self):
        """创建普通页面时必须填写组件标识。"""
        response = self.client.post(
            "/api/rbac/pages/",
            {
                "name": "角色管理",
                "code": "component_role",
                "page_type": Page.Type.PAGE,
                "parent_id": self.directory.pk,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.message, "页面数据校验失败。")
        self.assertEqual(
            response.data["component_key"],
            ["普通页面必须选择前端组件。"],
        )

    def test_directory_rejects_component_key(self):
        """创建目录时不能填写组件标识。"""
        response = self.client.post(
            "/api/rbac/pages/",
            {
                "name": "业务管理",
                "code": "component_business",
                "page_type": Page.Type.DIRECTORY,
                "component_key": "business-management",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            response.data["component_key"],
            ["目录不能设置前端组件。"],
        )

    def test_invalid_component_key_is_rejected(self):
        """组件标识格式错误时不能创建页面。"""
        response = self.client.post(
            "/api/rbac/pages/",
            {
                "name": "角色管理",
                "code": "component_role",
                "page_type": Page.Type.PAGE,
                "parent_id": self.directory.pk,
                "component_key": "Role_Management",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            response.data["component_key"],
            ["组件标识只能包含小写字母、数字和短横线。"],
        )

    def test_update_page_component_key(self):
        """修改页面时可以更换组件标识。"""
        response = self.client.patch(
            f"/api/rbac/pages/{self.page.pk}/",
            {"component_key": "shared-user-management"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.data["component_key"],
            "shared-user-management",
        )

    def test_change_page_to_directory_clears_component_key(self):
        """普通页面改成目录时自动清空组件标识。"""
        response = self.client.patch(
            f"/api/rbac/pages/{self.page.pk}/",
            {"page_type": Page.Type.DIRECTORY},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIsNone(response.data["component_key"])
