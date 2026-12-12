"""将新版连接管理和库存查询移出旧海外仓菜单。"""

from django.db import migrations


def move_menu_pages(apps, schema_editor):
    """沿用已有页面记录和角色授权，只更新菜单属性。"""
    Page = apps.get_model("rbac", "Page")
    pages = Page.objects.using(schema_editor.connection.alias)
    pages.filter(code="overseas_warehouse_configuration").update(
        name="第三方连接管理",
        route_path="/integrations/connections",
        component_key="integration-connections",
        parent_id=None,
        sort_order=3,
        is_visible=True,
    )
    pages.filter(code="overseas_warehouse_inventory").update(
        route_path="/inventory/stock",
        parent_id=None,
        sort_order=4,
        is_visible=True,
    )
    pages.filter(code__in=["overseas_warehouse", "overseas_warehouse_bundles"]).update(
        is_visible=False,
    )


def restore_menu_pages(apps, schema_editor):
    """恢复旧版菜单结构和原有默认可见性。"""
    Page = apps.get_model("rbac", "Page")
    pages = Page.objects.using(schema_editor.connection.alias)
    parent_id = pages.filter(code="overseas_warehouse").values_list("pk", flat=True).first()
    pages.filter(code="overseas_warehouse_configuration").update(
        name="海外仓配置",
        route_path="/overseas-warehouse/configuration",
        component_key="overseas-warehouse-configuration",
        parent_id=parent_id,
        sort_order=1,
        is_visible=False,
    )
    pages.filter(code="overseas_warehouse_inventory").update(
        route_path="/overseas-warehouse/inventory",
        parent_id=parent_id,
        sort_order=2,
        is_visible=False,
    )
    pages.filter(code="overseas_warehouse").update(is_visible=False)
    pages.filter(code="overseas_warehouse_bundles").update(is_visible=True)


class Migration(migrations.Migration):
    dependencies = [
        ("rbac", "0003_page_component_key"),
    ]

    operations = [
        migrations.RunPython(move_menu_pages, restore_menu_pages),
    ]
