"""
-*- coding: utf-8 -*-
@File  : 0006_warehouse_bundle_menu.py
@Author: 61ackPink
@Time : 2026/12/13
@Desc : 将组合查询移动到仓库目录，统一组合权限编码并保留已有授权
"""

from django.db import migrations


# 原地修改编码，保留角色关联的页面 ID 和权限 ID。
PAGE_CODES = {
    "overseas_warehouse_configuration": "integrations_connection",
    "overseas_warehouse_inventory": "inventory_stock",
    "overseas_warehouse_bundles": "inventory_bundles",
}

PERMISSION_CODES = {
    "inventory.view": "inventory.stock.view",
    "inventory_bundles.view": "inventory.bundles.view",
}

CONNECTION_PERMISSIONS = [
    "integrations.connection.view",
    "integrations.connection.create",
    "integrations.connection.update",
    "integrations.connection.credentials",
    "integrations.connection.delete",
    "integrations.connection.test",
]


def move_bundle_menu(apps, schema_editor):
    """统一页面和权限编码，将组合查询移到仓库目录。"""
    alias = schema_editor.connection.alias
    pages = apps.get_model("rbac", "Page").objects.using(alias)
    permissions = apps.get_model("rbac", "Permission").objects.using(alias)

    # 1. 空库由初始化命令登记。编码冲突时由唯一约束阻止覆盖已有授权。
    for old_code, new_code in PAGE_CODES.items():
        pages.filter(code=old_code).update(code=new_code)
    for old_code, new_code in PERMISSION_CODES.items():
        permissions.filter(code=old_code).update(code=new_code)

    # 2. 将新版连接操作归入连接管理页面，旧操作保留为独立记录。
    connection_page = pages.filter(code="integrations_connection").first()
    if connection_page:
        permissions.filter(code__in=CONNECTION_PERMISSIONS).update(page_id=connection_page.pk)
        permissions.filter(
            page_id=connection_page.pk,
            code__in=["overseas_warehouse.view", "overseas_warehouse.manage_connections"],
        ).update(page_id=None)

    # 3. 库存查询和组合查询共用仓库目录。
    bundle = pages.filter(code="inventory_bundles").first()
    if bundle is None:
        return

    directory, _ = pages.get_or_create(
        code="warehouse",
        defaults={
            "name": "仓库", "page_type": "directory", "route_path": "/warehouse",
            "icon": "box-seam", "sort_order": 4,
        },
    )
    if directory.page_type != "directory" or directory.parent_id is not None:
        raise ValueError("页面编码 warehouse 已被其他页面或下级目录使用。")

    pages.filter(pk=bundle.pk).update(
        parent_id=directory.pk,
        route_path="/inventory/bundles",
        component_key="inventory-bundle-query",
        sort_order=5,
        is_visible=True,
    )
    permissions.filter(
        code__in=["inventory.bundles.view", "inventory.bundles.sync"],
    ).update(page_id=bundle.pk)

    # 4. 仅为已经拥有组合页面的角色补充仓库目录授权。
    RolePage = apps.get_model("rbac", "RolePage")
    role_pages = RolePage.objects.using(alias)
    existing_roles = role_pages.filter(page_id=directory.pk).values_list("role_id", flat=True)
    missing_roles = role_pages.filter(page_id=bundle.pk).exclude(role_id__in=existing_roles)
    role_pages.bulk_create([
        RolePage(role_id=role_id, page_id=directory.pk)
        for role_id in missing_roles.values_list("role_id", flat=True)
    ])


def restore_bundle_menu(apps, schema_editor):
    """恢复原编码和页面归属，保留其他页面共用的仓库目录授权。"""
    alias = schema_editor.connection.alias
    pages = apps.get_model("rbac", "Page").objects.using(alias)
    permissions = apps.get_model("rbac", "Permission").objects.using(alias)

    legacy = pages.filter(code="overseas_warehouse").first()
    pages.filter(code="inventory_bundles").update(
        parent_id=legacy.pk if legacy else None,
        route_path="/overseas-warehouse/bundles",
        sort_order=3,
        is_visible=False,
    )
    permissions.filter(code__in=CONNECTION_PERMISSIONS + ["inventory.bundles.sync"]).update(page_id=None)
    connection_page = pages.filter(code="integrations_connection").first()
    if connection_page:
        permissions.filter(
            code__in=["overseas_warehouse.view", "overseas_warehouse.manage_connections"],
        ).update(page_id=connection_page.pk)

    for old_code, new_code in PERMISSION_CODES.items():
        permissions.filter(code=new_code).update(code=old_code)
    for old_code, new_code in PAGE_CODES.items():
        pages.filter(code=new_code).update(code=old_code)


class Migration(migrations.Migration):

    dependencies = [
        ("rbac", "0005_warehouse_inventory_menu"),
    ]

    operations = [
        migrations.RunPython(move_bundle_menu, restore_bundle_menu),
    ]