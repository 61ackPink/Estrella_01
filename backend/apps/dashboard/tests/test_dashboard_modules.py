"""
-*- coding: utf-8 -*-
@File  : test_dashboard_modules.py
@Author: 61ackPink
@Time  : 2026/11/10
@Desc  : 模块化仪表盘接口测试
"""

from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.assets.models import ImageAsset
from apps.dashboard.services import get_user_data
from apps.products.models import Product, ProductCategory, ProductTag
from apps.rbac.models import Page, Permission, Role
from apps.users.models import User


class DashboardModuleApiTests(TestCase):
    """综合总览和系统仪表盘接口测试。"""

    def setUp(self):
        """准备系统统计和四项查看权限。"""
        self.client = APIClient()
        self.user = User.objects.create(
            username="DashboardModuleRoot",
            nickname="模块仪表盘管理员",
            status=User.Status.ACTIVE,
            is_root=True,
        )
        User.objects.create(
            username="DashboardPending",
            nickname="待审核用户",
            status=User.Status.PENDING_REVIEW,
        )
        User.objects.create(
            username="DashboardRejected",
            nickname="拒绝用户",
            status=User.Status.REJECTED,
        )
        User.objects.create(
            username="DashboardDisabled",
            nickname="停用用户",
            status=User.Status.DISABLED,
        )

        self.role = Role.objects.create(
            name="系统查看角色",
            code="dashboard_system_viewer",
        )
        Role.objects.create(
            name="停用系统角色",
            code="dashboard_disabled_role",
            is_active=False,
        )

        directory = Page.objects.create(
            name="系统管理",
            code="dashboard_module_system",
            page_type=Page.Type.DIRECTORY,
        )
        permission_data = [
            ("users.view", "用户管理", "dashboard_module_user"),
            ("roles.view", "角色管理", "dashboard_module_role"),
            ("pages.view", "页面管理", "dashboard_module_page"),
            (
                "permissions.view",
                "操作权限管理",
                "dashboard_module_permission",
            ),
        ]
        self.permissions = {}

        for permission_code, page_name, page_code in permission_data:
            page = Page.objects.create(
                name=page_name,
                code=page_code,
                parent=directory,
                component_key=page_code.replace("_", "-"),
            )
            permission = Permission.objects.create(
                name=f"查看{page_name}",
                code=permission_code,
                page=page,
            )
            self.permissions[permission_code] = permission

        self.client.force_authenticate(self.user)

    def grant_only(self, permission_code):
        """把当前根管理员改成只拥有一项查看权限的普通用户。"""
        permission = self.permissions[permission_code]
        self.role.pages.set([permission.page])
        self.role.permissions.set([permission])
        self.user.is_root = False
        self.user.role = self.role
        self.user.save(update_fields=["is_root", "role"])

    def test_root_receives_all_dashboard_data(self):
        """根管理员可以取得两个接口的全部系统统计。"""
        overview = self.client.get("/api/dashboard/overview/")
        system = self.client.get("/api/dashboard/system/")

        self.assertEqual(overview.status_code, status.HTTP_200_OK)
        self.assertEqual(system.status_code, status.HTTP_200_OK)
        self.assertIsNotNone(overview.data["system"])
        self.assertIsNotNone(system.data["users"])
        self.assertIsNotNone(system.data["roles"])
        self.assertIsNotNone(system.data["pages"])
        self.assertIsNotNone(system.data["permissions"])

    def test_product_dashboard_counts_all_statuses_and_preserves_zero(self):
        """空商品表返回真实零值，随后按商品主档状态汇总。"""
        url = "/api/dashboard/products/"
        empty = self.client.get(url)
        self.assertEqual(empty.status_code, status.HTTP_200_OK)
        self.assertEqual(empty.json()["data"]["products"], {
            "total": 0, "draft": 0, "active": 0, "disabled": 0,
        })

        for product_status in (
            Product.Status.DRAFT,
            Product.Status.DRAFT,
            Product.Status.ACTIVE,
            Product.Status.DISABLED,
        ):
            Product.objects.create(status=product_status)

        ProductCategory.objects.create(name="临时分类", is_active=False)
        ProductTag.objects.create(name="临时标签")
        ImageAsset.objects.create(
            file="tests/dashboard.png", image_format=ImageAsset.Format.PNG,
            mime_type="image/png", file_size=100, width=10, height=10,
        )
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()["data"]
        self.assertEqual(data["products"], {
            "total": 4, "draft": 2, "active": 1, "disabled": 1,
        })
        self.assertEqual(data["categories"]["disabled"], 1)
        self.assertEqual(data["tags"], {"total": 1, "active": 1, "disabled": 0})
        self.assertEqual(data["images"], {"total": 1, "jpeg": 0, "png": 1, "webp": 0})

    def test_product_dashboard_limits_each_card_to_its_page_permission(self):
        """每张卡片只在拥有对应页面和操作权限时返回数据。"""
        url = "/api/dashboard/products/"
        self.grant_only("users.view")
        self.assertTrue(all(item is None for item in self.client.get(url).data.values()))

        for page_code, permission_code, visible_fields in (
            ("products_master", "products.view", {"products"}),
            ("products_taxonomy", "products_taxonomy.view", {"categories", "tags"}),
            ("products_asset", "assets.view", {"images"}),
        ):
            with self.subTest(permission_code=permission_code):
                page = Page.objects.create(name=page_code, code=page_code)
                permission = Permission.objects.create(
                    name=permission_code, code=permission_code, page=page,
                )
                self.role.permissions.set([permission])
                self.assertTrue(all(item is None for item in self.client.get(url).data.values()))
                self.role.pages.set([page])
                self.assertEqual(
                    {field for field, value in self.client.get(url).data.items() if value is not None},
                    visible_fields,
                )

    def test_only_users_view_returns_user_data(self):
        """只有用户查看权限时只返回用户统计。"""
        self.grant_only("users.view")

        overview = self.client.get("/api/dashboard/overview/")
        system = self.client.get("/api/dashboard/system/")

        self.assertEqual(overview.data["system"]["user_total"], 4)
        self.assertIsNone(overview.data["system"]["role_total"])
        self.assertIsNotNone(system.data["users"])
        self.assertIsNone(system.data["roles"])
        self.assertIsNone(system.data["pages"])
        self.assertIsNone(system.data["permissions"])

    def test_only_roles_view_returns_role_data(self):
        """只有角色查看权限时只返回角色统计。"""
        self.grant_only("roles.view")

        overview = self.client.get("/api/dashboard/overview/")
        system = self.client.get("/api/dashboard/system/")

        self.assertIsNone(overview.data["system"]["user_total"])
        self.assertEqual(overview.data["system"]["role_total"], 2)
        self.assertIsNone(system.data["users"])
        self.assertIsNotNone(system.data["roles"])
        self.assertIsNone(system.data["pages"])
        self.assertIsNone(system.data["permissions"])

    def test_no_system_permission_returns_null(self):
        """没有系统查看权限时不返回真实统计。"""
        self.user.is_root = False
        self.user.role = None
        self.user.save(update_fields=["is_root", "role"])

        overview = self.client.get("/api/dashboard/overview/")
        system = self.client.get("/api/dashboard/system/")

        self.assertIsNone(overview.data["system"])
        self.assertEqual(
            system.data,
            {
                "users": None,
                "roles": None,
                "pages": None,
                "permissions": None,
            },
        )

    def test_user_status_counts_do_not_overlap(self):
        """四种用户状态分别统计且总数一致。"""
        response = self.client.get("/api/dashboard/system/")
        users = response.data["users"]

        self.assertEqual(users["total"], 4)
        self.assertEqual(users["active"], 1)
        self.assertEqual(users["pending"], 1)
        self.assertEqual(users["rejected"], 1)
        self.assertEqual(users["disabled"], 1)
        self.assertEqual(
            users["total"],
            users["active"]
            + users["pending"]
            + users["rejected"]
            + users["disabled"],
        )

    def test_response_wrapper_is_consistent(self):
        """两个接口保持统一响应结构和各自消息。"""
        overview = self.client.get("/api/dashboard/overview/").json()
        system = self.client.get("/api/dashboard/system/").json()

        self.assertEqual(set(overview), {"code", "message", "data"})
        self.assertEqual(set(system), {"code", "message", "data"})
        self.assertEqual(overview["code"], 200)
        self.assertEqual(overview["message"], "获取综合总览成功。")
        self.assertEqual(system["code"], 200)
        self.assertEqual(system["message"], "获取系统仪表盘成功。")

    def test_old_summary_endpoint_is_removed(self):
        """旧仪表盘汇总接口不再提供访问。"""
        response = self.client.get("/api/dashboard/summary/")

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class DashboardEmptyDataTests(TestCase):
    """空数据和无权限返回值区分测试。"""

    def test_empty_user_table_returns_real_zero(self):
        """用户表没有数据时统计值应为真实的零。"""
        data = get_user_data()

        self.assertEqual(
            data,
            {
                "total": 0,
                "active": 0,
                "pending": 0,
                "rejected": 0,
                "disabled": 0,
            },
        )

    def test_root_sees_zero_while_missing_permission_returns_null(self):
        """真实零和无权查看的空值可以明确区分。"""
        root_user = User.objects.create(
            username="EmptyDashboardRoot",
            nickname="空数据根管理员",
            status=User.Status.ACTIVE,
            is_root=True,
        )
        client = APIClient()
        client.force_authenticate(root_user)

        root_response = client.get("/api/dashboard/system/")
        self.assertEqual(root_response.data["roles"]["total"], 0)
        self.assertEqual(root_response.data["pages"]["total"], 0)
        self.assertEqual(root_response.data["permissions"]["total"], 0)

        root_user.is_root = False
        root_user.save(update_fields=["is_root"])
        normal_response = client.get("/api/dashboard/system/")

        self.assertIsNone(normal_response.data["roles"])
        self.assertIsNone(normal_response.data["pages"])
        self.assertIsNone(normal_response.data["permissions"])
