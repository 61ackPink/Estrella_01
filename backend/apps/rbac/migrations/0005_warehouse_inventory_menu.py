"""把已登记的库存查询移到仓库目录，保留已有页面授权。"""

from django.db import migrations


def move_inventory_menu(apps, schema_editor):
    """沿用库存页面，只补目录和现有角色需要的目录入口。"""
    alias = schema_editor.connection.alias
    pages = apps.get_model("rbac", "Page").objects.using(alias)
    RolePage = apps.get_model("rbac", "RolePage")
    role_pages = RolePage.objects.using(alias)
    inventory = pages.filter(code="overseas_warehouse_inventory").first()
    if inventory is None:
        # 空库由初始化命令登记完整页面，迁移只处理已有记录。
        return

    directory, _ = pages.get_or_create(
        code="warehouse",
        defaults={
            "name": "仓库",
            "page_type": "directory",
            "route_path": "/warehouse",
            "icon": "box-seam",
            "sort_order": 4,
        },
    )
    if directory.page_type != "directory" or directory.parent_id is not None:
        raise ValueError("页面编码 warehouse 已被其他页面或下级目录使用。")

    pages.filter(pk=inventory.pk).update(parent_id=directory.pk)
    # 侧栏按角色授权返回目录，只给本来已能访问库存的角色补上目录关联。
    existing_roles = role_pages.filter(page_id=directory.pk).values_list("role_id", flat=True)
    missing_roles = role_pages.filter(page_id=inventory.pk).exclude(role_id__in=existing_roles)
    role_pages.bulk_create([
        RolePage(role_id=role_id, page_id=directory.pk)
        for role_id in missing_roles.values_list("role_id", flat=True)
    ])


def restore_inventory_menu(apps, schema_editor):
    """回退库存菜单的归属，保留可能已被其他页面使用的仓库目录。"""
    pages = apps.get_model("rbac", "Page").objects.using(schema_editor.connection.alias)
    pages.filter(code="overseas_warehouse_inventory", parent__code="warehouse").update(parent_id=None)


class Migration(migrations.Migration):
    dependencies = [("rbac", "0004_integration_inventory_menu")]

    operations = [migrations.RunPython(move_inventory_menu, restore_inventory_menu)]
