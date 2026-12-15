"""
-*- coding: utf-8 -*-
@File  : test_08_init_permissions.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : RBAC系统页面和权限初始化测试
"""

from io import StringIO
from importlib import import_module
from types import SimpleNamespace

from django.apps import apps
from django.core.management import call_command
from django.db import connection
from django.test import TestCase

from apps.rbac.config.initial_permissions import AUDIT_DENIAL_PERMISSION_CODES
from apps.rbac.models import Page, Permission, Role
from apps.rbac.services.user_access_service import get_user_access_data


class InitPermissionsTests(TestCase):
    """RBAC系统页面和操作权限初始化测试。"""

    def run_command(self):
        """执行初始化命令并返回输出。"""
        output = StringIO()
        call_command(
            "init_rbac_permissions",
            stdout=output,
        )

        return output.getvalue()

    def test_empty_database_creates_pages_and_permissions(self):
        """空数据库可以一次创建系统页面和权限。"""
        output = self.run_command()

        self.assertEqual(Page.objects.count(), 15)
        self.assertEqual(Permission.objects.count(), 49)
        credentials = Permission.objects.get(code="integrations.connection.credentials")
        self.assertEqual(credentials.page.code, "integrations_connection")
        self.assertTrue(credentials.is_active)
        self.assertTrue(credentials.is_system)
        connection_create = Permission.objects.get(code="integrations.connection.create")
        self.assertEqual(connection_create.page.code, "integrations_connection")
        self.assertTrue(connection_create.is_system)
        self.assertTrue(connection_create.is_active)
        warehouse_page = Page.objects.get(code="integrations_connection")
        self.assertIsNone(warehouse_page.parent_id)
        self.assertTrue(warehouse_page.is_visible)
        self.assertEqual(warehouse_page.name, "第三方连接管理")
        self.assertEqual(warehouse_page.route_path, "/integrations/connections")
        self.assertEqual(warehouse_page.component_key, "integration-connections")
        inventory_page = Page.objects.get(code="inventory_stock")
        warehouse_directory = Page.objects.get(code="warehouse")
        self.assertEqual(warehouse_directory.name, "仓库")
        self.assertEqual(warehouse_directory.page_type, Page.Type.DIRECTORY)
        self.assertIsNone(warehouse_directory.parent_id)
        self.assertTrue(warehouse_directory.is_visible)
        self.assertEqual(inventory_page.parent_id, warehouse_directory.pk)
        self.assertTrue(inventory_page.is_visible)
        self.assertEqual(inventory_page.route_path, "/inventory/stock")
        self.assertEqual(inventory_page.component_key, "inventory-query")
        mapping = Permission.objects.get(code="inventory.product_mapping.manage")
        self.assertEqual(mapping.page_id, inventory_page.pk)
        self.assertEqual(mapping.name, "商品关联管理")
        self.assertTrue(mapping.is_active)
        self.assertTrue(mapping.is_system)
        self.assertIn(mapping.code, AUDIT_DENIAL_PERMISSION_CODES)
        bundle_page = Page.objects.get(code="inventory_bundles")
        self.assertEqual(bundle_page.parent_id, warehouse_directory.pk)
        self.assertTrue(bundle_page.parent.is_visible)
        self.assertEqual(bundle_page.route_path, "/inventory/bundles")
        self.assertEqual(bundle_page.component_key, "inventory-bundle-query")
        self.assertTrue(bundle_page.is_visible)
        self.assertTrue(bundle_page.is_active)
        self.assertEqual(
            set(Permission.objects.filter(page=bundle_page).values_list("code", flat=True)),
            {"inventory.bundles.view", "inventory.bundles.sync"},
        )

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

        self.assertIn("页面新增15项", output)
        self.assertIn("权限新增49项", output)

    def test_permissions_are_linked_to_correct_pages(self):
        """页面权限应关联到对应页面，独立权限没有页面。"""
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
            "integrations": "integrations_connection",
            "inventory": "inventory_stock",
        }

        for permission in Permission.objects.select_related("page"):
            module = permission.code.split(".", 1)[0]

            with self.subTest(permission_code=permission.code):
                if permission.code in {
                    "warehouse.catalog.sync",
                    "warehouse.catalog.view",
                    "warehouse.catalog.change_status",
                    "warehouse.defaults.change",
                }:
                    self.assertIsNone(permission.page_id)
                    continue

                expected_page_code = expected_page_codes[module]
                if permission.code.startswith("inventory.bundles."):
                    expected_page_code = "inventory_bundles"
                if permission.code == "products.manage_taxonomy":
                    expected_page_code = "products_taxonomy"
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
        output = self.run_command()

        old_page.refresh_from_db()
        old_permission.refresh_from_db()

        self.assertEqual(Page.objects.count(), 15)
        self.assertEqual(Permission.objects.count(), 49)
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
        self.assertIn("页面新增14项、更新1项", output)
        self.assertIn("权限新增48项、更新1项", output)

    def test_command_can_be_run_repeatedly(self):
        """重复初始化保留新版菜单的可见性设置，隐藏旧版入口。"""
        self.run_command()
        Page.objects.filter(code="integrations_connection").update(is_visible=False)
        Page.objects.filter(code="overseas_warehouse").update(is_visible=True)
        Page.objects.filter(code="inventory_bundles").update(is_visible=False)
        output = self.run_command()

        self.assertEqual(Page.objects.count(), 15)
        self.assertEqual(Permission.objects.count(), 49)
        self.assertFalse(Page.objects.get(code="integrations_connection").is_visible)
        self.assertFalse(Page.objects.get(code="overseas_warehouse").is_visible)
        self.assertFalse(Page.objects.get(code="inventory_bundles").is_visible)
        self.assertIn("页面新增0项、更新15项", output)
        self.assertIn("权限新增0项、更新49项", output)

    def test_inventory_menu_move_preserves_existing_role_access(self):
        """移动库存页面后，原有角色能看到仓库目录，其他角色不会拿到授权。"""
        inventory = Page.objects.create(
            code="overseas_warehouse_inventory",
            name="库存查询",
            route_path="/inventory/stock",
            component_key="inventory-query",
        )
        permission = Permission.objects.create(code="inventory.view", name="查看库存", page=inventory)
        role = Role.objects.create(code="stock-reader", name="库存查看")
        role.pages.add(inventory)
        role.permissions.add(permission)
        unrelated_role = Role.objects.create(code="other", name="其他角色")
        migration = import_module("apps.rbac.migrations.0005_warehouse_inventory_menu")
        schema_editor = SimpleNamespace(connection=connection)

        migration.move_inventory_menu(apps, schema_editor)
        migration.move_inventory_menu(apps, schema_editor)

        inventory.refresh_from_db()
        self.assertEqual(inventory.parent.code, "warehouse")
        self.assertEqual(inventory.route_path, "/inventory/stock")
        self.assertEqual(role.pages.count(), 2)
        access = get_user_access_data(SimpleNamespace(role=role, is_root=False))
        self.assertEqual(access["pages"][0]["code"], "warehouse")
        self.assertEqual(access["pages"][0]["children"][0]["id"], inventory.pk)
        self.assertEqual(access["permission_codes"], ["inventory.view"])
        self.assertFalse(unrelated_role.pages.exists())

    def test_bundle_menu_migration_preserves_grants(self):
        """旧角色保留页面和操作授权，重复初始化也不会把查看升级为同步。"""
        self.run_command()
        migration = import_module("apps.rbac.migrations.0006_warehouse_bundle_menu")
        editor = SimpleNamespace(connection=connection)
        migration.restore_bundle_menu(apps, editor)
        bundle = Page.objects.get(code="overseas_warehouse_bundles")
        view = Permission.objects.get(code="inventory_bundles.view")
        role = Role.objects.create(code="reader", name="组合查看")
        role.pages.add(bundle)
        role.permissions.add(view)
        other = Role.objects.create(code="other", name="其他角色")

        migration.move_bundle_menu(apps, editor)
        self.run_command()

        bundle.refresh_from_db()
        view.refresh_from_db()
        self.assertEqual(bundle.code, "inventory_bundles")
        self.assertEqual(bundle.parent.code, "warehouse")
        self.assertTrue(bundle.is_visible)
        self.assertEqual(view.code, "inventory.bundles.view")
        self.assertEqual(role.permissions.get().pk, view.pk)
        self.assertSetEqual(set(role.pages.values_list("pk", flat=True)), {bundle.pk, bundle.parent_id})
        self.assertFalse(other.pages.exists())
        self.assertEqual(Permission.objects.get(code="inventory.bundles.sync").page_id, bundle.pk)
