"""
-*- coding: utf-8 -*-
@File  : 0004_rename_warehouse_menu.py
@Author: 61ackPink
@Time  : 2026/11/29
@Desc  : 更新已有海外仓菜单的默认名称
"""

from django.db import migrations


MENU_NAMES = (
    ("inventory", "库存管理", "海外仓"),
    ("inventory_settings", "库存设置", "海外仓配置"),
)


def rename_menus(apps, schema_editor):
    pages = apps.get_model("rbac", "Page").objects.using(schema_editor.connection.alias)
    for code, old_name, new_name in MENU_NAMES:
        # 只改旧默认名称。管理员手动改过的名字、菜单开关和授权都照旧。
        pages.filter(code=code, name=old_name).update(name=new_name)


def restore_menus(apps, schema_editor):
    pages = apps.get_model("rbac", "Page").objects.using(schema_editor.connection.alias)
    for code, old_name, new_name in MENU_NAMES:
        pages.filter(code=code, name=new_name).update(name=old_name)


class Migration(migrations.Migration):
    dependencies = [("rbac", "0003_page_component_key")]
    operations = [migrations.RunPython(rename_menus, restore_menus)]
