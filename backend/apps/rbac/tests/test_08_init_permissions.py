"""
-*- coding: utf-8 -*-
@File  : test_08_init_permissions.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : RBAC系统页面和权限初始化测试
"""

from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from apps.rbac.models import Page, Permission, Role, RolePage


class InitPermissionsTests(TestCase):
    """RBAC系统页面和操作权限初始化测试。"""

    def run_command(self, **options):
        """执行初始化命令并返回输出。"""
        output = StringIO()
        call_command(
            "init_rbac_permissions",
            stdout=output,
            **options,
        )

        return output.getvalue()

    def test_inventory_only_initialization_preserves_other_modules_and_role_grants(self):
        product = Page.objects.create(code="product_management", name="旧商品页面", is_visible=False)
        legacy_permission = Permission.objects.create(code="products.view", name="原查看权限", page=product)
        role = Role.objects.create(code="existing_role", name="现有角色")
        role.permissions.add(legacy_permission)

        first = self.run_command(inventory_only=True)
        second = self.run_command(inventory_only=True)

        self.assertIn("页面新增3项", first)
        self.assertIn("权限新增6项", first)
        self.assertIn("页面新增0项", second)
        self.assertIn("权限新增0项", second)
        self.assertEqual(Page.objects.count(), 4)
        self.assertEqual(Permission.objects.count(), 7)
        product.refresh_from_db()
        legacy_permission.refresh_from_db()
        self.assertEqual(product.code, "product_management")
        self.assertFalse(product.is_visible)
        self.assertEqual(legacy_permission.name, "原查看权限")
        self.assertEqual(list(role.permissions.all()), [legacy_permission])
        self.assertEqual(Permission.objects.get(code="inventory.view").page.code, "inventory_stock")
        self.assertFalse(Page.objects.filter(code__startswith="inventory", is_visible=True).exists())

    def test_empty_database_creates_pages_and_permissions(self):
        """空数据库可以一次创建系统页面和权限。"""
        output = self.run_command()

        self.assertEqual(Page.objects.count(), 13)
        self.assertEqual(Permission.objects.count(), 41)

        directory = Page.objects.get(code="system")
        self.assertEqual(
            directory.page_type,
            Page.Type.DIRECTORY,
        )
        self.assertIsNone(directory.parent_id)
        self.assertIsNone(directory.component_key)

        expected_routes = {
            "system_user": "/admin/users",
            "system_role": "/admin/roles",
            "system_page": "/admin/pages",
            "system_permission": "/admin/permissions",
            "system_audit": "/admin/audit-logs",
        }
        expected_component_keys = {
            "system_user": "user-management",
            "system_role": "role-management",
            "system_page": "page-management",
            "system_permission": "permission-management",
            "system_audit": "audit-log-management",
        }

        for page_code, route_path in expected_routes.items():
            with self.subTest(page_code=page_code):
                page = Page.objects.get(code=page_code)
                self.assertEqual(page.page_type, Page.Type.PAGE)
                self.assertEqual(page.parent_id, directory.pk)
                self.assertEqual(page.route_path, route_path)
                self.assertEqual(
                    page.component_key,
                    expected_component_keys[page_code],
                )
                self.assertTrue(page.is_visible)
                self.assertTrue(page.is_active)

        product_directory = Page.objects.get(code="products")
        self.assertEqual(
            product_directory.page_type,
            Page.Type.DIRECTORY,
        )
        self.assertIsNone(product_directory.parent_id)
        self.assertIsNone(product_directory.component_key)

        product_page = Page.objects.get(code="products_master")
        self.assertEqual(product_page.parent_id, product_directory.pk)
        self.assertEqual(product_page.name, "商品主档")
        self.assertEqual(product_page.route_path, "/products/master")
        self.assertEqual(
            product_page.component_key,
            "product-management",
        )
        self.assertFalse(product_page.is_visible)
        self.assertTrue(product_page.is_active)

        taxonomy_page = Page.objects.get(code="products_taxonomy")
        self.assertEqual(taxonomy_page.parent_id, product_directory.pk)
        self.assertEqual(taxonomy_page.name, "分类与标签")
        self.assertEqual(
            taxonomy_page.route_path,
            "/products/taxonomy",
        )
        self.assertEqual(
            taxonomy_page.component_key,
            "product-taxonomy-management",
        )
        self.assertFalse(taxonomy_page.is_visible)
        self.assertTrue(taxonomy_page.is_active)

        asset_page = Page.objects.get(code="products_asset")
        self.assertEqual(asset_page.parent_id, product_directory.pk)
        self.assertEqual(asset_page.route_path, "/products/assets")
        self.assertEqual(
            asset_page.component_key,
            "asset-management",
        )
        self.assertTrue(asset_page.is_visible)

        status_permission = Permission.objects.get(
            code="products.change_status",
        )
        self.assertEqual(status_permission.name, "修改商品状态")
        self.assertEqual(status_permission.page_id, product_page.pk)
        self.assertTrue(status_permission.is_active)

        sensitive_permissions = Permission.objects.filter(
            code__in={
                "products.view_sensitive",
                "products.update_sensitive",
            },
            page=product_page,
            is_active=True,
        )
        self.assertEqual(sensitive_permissions.count(), 2)

        delete_permission = Permission.objects.get(code="products.delete")
        self.assertEqual(delete_permission.name, "删除商品")
        self.assertEqual(delete_permission.page_id, product_page.pk)

        excel_permissions = Permission.objects.filter(
            code__in={
                "products.import_excel",
                "products.export_excel",
            },
            page=product_page,
            is_active=True,
        )
        self.assertEqual(excel_permissions.count(), 2)

        attachment_permissions = Permission.objects.filter(
            code__in={
                "products.view_attachments",
                "products.access_attachments",
                "products.manage_attachments",
            },
            page=product_page,
            is_active=True,
        )
        self.assertEqual(attachment_permissions.count(), 3)

        taxonomy_permission = Permission.objects.get(
            code="products.manage_taxonomy",
        )
        self.assertEqual(taxonomy_permission.page_id, taxonomy_page.pk)
        taxonomy_view_permission = Permission.objects.get(
            code="products_taxonomy.view",
        )
        self.assertEqual(
            taxonomy_view_permission.page_id,
            taxonomy_page.pk,
        )

        self.assertIn("页面新增13项", output)
        self.assertIn("权限新增41项", output)

    def test_inventory_pages_are_hidden_and_have_their_own_permissions(self):
        """库存目录和页面保持隐藏，每个页面拥有独立的权限集合。"""
        self.run_command()
        directory = Page.objects.get(code="inventory")
        self.assertEqual(directory.name, "海外仓")
        self.assertEqual(directory.page_type, Page.Type.DIRECTORY)
        self.assertEqual(directory.route_path, "/inventory")
        self.assertIsNone(directory.parent_id)
        self.assertIsNone(directory.component_key)
        self.assertFalse(directory.is_visible)
        self.assertTrue(directory.is_active)

        expected_pages = {
            "inventory_stock": (
                "库存查询",
                "/inventory/stock",
                "inventory-management",
                {"inventory.view", "inventory.export_stock"},
            ),
            "inventory_settings": (
                "海外仓配置",
                "/inventory/settings",
                "inventory-settings-management",
                {
                    "inventory_settings.view",
                    "inventory.manage_providers",
                    "inventory.manage_connections",
                    "inventory.test_connections",
                },
            ),
        }
        for code, (name, route, component, permissions) in expected_pages.items():
            with self.subTest(page_code=code):
                page = Page.objects.get(code=code)
                self.assertEqual(page.name, name)
                self.assertEqual(page.parent_id, directory.pk)
                self.assertEqual(page.page_type, Page.Type.PAGE)
                self.assertEqual(page.route_path, route)
                self.assertEqual(page.component_key, component)
                self.assertFalse(page.is_visible)
                self.assertTrue(page.is_active)
                self.assertEqual(set(page.permissions.values_list("code", flat=True)), permissions)
                self.assertFalse(page.permissions.exclude(is_active=True, is_system=True).exists())

    def test_permissions_are_linked_to_correct_pages(self):
        """系统权限应关联到各自的管理页面。"""
        self.run_command()

        expected_page_codes = {
            "users": "system_user",
            "roles": "system_role",
            "pages": "system_page",
            "permissions": "system_permission",
            "audit_logs": "system_audit",
            "assets": "products_asset",
            "products": "products_master",
            "products_taxonomy": "products_taxonomy",
            "inventory": "inventory_stock",
            "inventory_settings": "inventory_settings",
        }

        for permission in Permission.objects.select_related("page"):
            module = permission.code.split(".", 1)[0]

            with self.subTest(permission_code=permission.code):
                expected_page_code = expected_page_codes[module]
                if permission.code == "products.manage_taxonomy":
                    expected_page_code = "products_taxonomy"
                if permission.code in {
                    "inventory.manage_providers",
                    "inventory.manage_connections",
                    "inventory.test_connections",
                }:
                    expected_page_code = "inventory_settings"
                self.assertEqual(permission.page.code, expected_page_code)
                self.assertEqual(
                    permission.page.page_type,
                    Page.Type.PAGE,
                )

    def test_existing_pages_and_permissions_are_updated(self):
        """已有数据应更新而不是重复创建。"""
        old_page = Page.objects.create(
            name="旧用户页",
            code="system_user",
            page_type=Page.Type.DIRECTORY,
            route_path="/old/users",
            is_visible=False,
            is_active=False,
        )
        old_permission = Permission.objects.create(
            name="旧查看用户",
            code="users.view",
            page=None,
            is_system=False,
            is_active=False,
        )
        legacy_product_page = Page.objects.create(
            name="旧商品页",
            code="product_management",
            route_path="/products/list",
            component_key="product-management",
        )
        legacy_asset_page = Page.objects.create(
            name="旧图片资源页",
            code="product_assets",
            route_path="/products/assets",
            component_key="asset-management",
        )
        role = Role.objects.create(
            name="旧商品页面角色",
            code="legacy_product_page_role",
        )
        RolePage.objects.create(role=role, page=legacy_product_page)

        output = self.run_command()

        old_page.refresh_from_db()
        old_permission.refresh_from_db()

        self.assertEqual(Page.objects.count(), 13)
        self.assertEqual(Permission.objects.count(), 41)
        self.assertEqual(old_page.name, "用户管理")
        self.assertEqual(old_page.page_type, Page.Type.PAGE)
        self.assertEqual(old_page.parent.code, "system")
        self.assertEqual(old_page.route_path, "/admin/users")
        self.assertEqual(
            old_page.component_key,
            "user-management",
        )
        self.assertTrue(old_page.is_visible)
        self.assertTrue(old_page.is_active)
        self.assertEqual(old_permission.name, "查看用户")
        self.assertEqual(old_permission.page_id, old_page.pk)
        self.assertTrue(old_permission.is_system)
        self.assertTrue(old_permission.is_active)
        legacy_product_page.refresh_from_db()
        legacy_asset_page.refresh_from_db()
        self.assertEqual(legacy_product_page.code, "products_master")
        self.assertEqual(legacy_asset_page.code, "products_asset")
        self.assertTrue(
            RolePage.objects.filter(
                role=role,
                page=legacy_product_page,
            ).exists()
        )
        self.assertIn("页面新增10项、更新3项", output)
        self.assertIn("权限新增40项、更新1项", output)

    def test_command_can_be_run_repeatedly(self):
        """重复执行命令不会产生重复数据。"""
        self.run_command()
        output = self.run_command()

        self.assertEqual(Page.objects.count(), 13)
        self.assertEqual(Permission.objects.count(), 41)
        self.assertIn("页面新增0项、更新13项", output)
        self.assertIn("权限新增0项、更新41项", output)

    def test_initialization_leaves_retired_inventory_permissions_and_grants_untouched(self):
        self.run_command(inventory_only=True)
        page = Page.objects.get(code="inventory_stock")
        export = Permission.objects.create(
            code="inventory.export_excel", name="旧导出权限", page=page, is_system=True, is_active=False,
        )
        mapping = Permission.objects.create(
            code="inventory.manage_mappings", name="旧映射权限", page=page, is_system=True, is_active=True,
        )
        role = Role.objects.create(code="legacy_inventory_role", name="旧库存角色")
        role.permissions.add(export, mapping)

        for inventory_only in (True, False):
            with self.subTest(inventory_only=inventory_only):
                self.run_command(inventory_only=inventory_only)
                export.refresh_from_db()
                mapping.refresh_from_db()
                self.assertFalse(export.is_active)
                self.assertTrue(mapping.is_active)
                self.assertEqual(export.name, "旧导出权限")
                self.assertEqual(mapping.name, "旧映射权限")
                self.assertEqual(set(role.permissions.values_list("pk", flat=True)), {export.pk, mapping.pk})
