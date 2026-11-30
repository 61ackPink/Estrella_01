"""
-*- coding: utf-8 -*-
@File  : 0005_register_stock_export_permission.py
@Author: 61ackPink
@Time  : 2026/11/29
@Desc  : 为已有库存页面登记实时导出权限
"""

from django.db import migrations


def register_export_permission(apps, schema_editor):
    alias = schema_editor.connection.alias
    page_id = apps.get_model("rbac", "Page").objects.using(alias).filter(
        code="inventory_stock",
    ).values_list("pk", flat=True).first()
    if page_id is None:
        # 空库没有页面，之后由初始化命令统一建立。
        return
    apps.get_model("rbac", "Permission").objects.using(alias).get_or_create(
        code="inventory.export_stock",
        defaults={
            "name": "导出实时库存",
            "description": "将单仓实时库存的当前页导出为 Excel。",
            "page_id": page_id,
            "is_system": True,
        },
    )


class Migration(migrations.Migration):
    dependencies = [("rbac", "0004_rename_warehouse_menu")]
    # 回退代码时保留权限和角色授权，重新升级可以继续使用。
    operations = [migrations.RunPython(register_export_permission, migrations.RunPython.noop)]
