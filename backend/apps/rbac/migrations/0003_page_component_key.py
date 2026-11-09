"""
-*- coding: utf-8 -*-
@File  : 0003_page_component_key.py
@Author: 61ackPink
@Time  : 2026/11/09
@Desc  : 页面增加前端组件标识
"""

from django.db import migrations, models


SYSTEM_COMPONENT_KEYS = {
    "system_user": "user-management",
    "system_role": "role-management",
    "system_page": "page-management",
    "system_permission": "permission-management",
}


def fill_system_component_keys(apps, schema_editor):
    """给现有系统页面补充前端组件标识。"""
    Page = apps.get_model("rbac", "Page")

    Page.objects.filter(page_type="directory").update(
        component_key=None,
    )

    for page_code, component_key in SYSTEM_COMPONENT_KEYS.items():
        Page.objects.filter(code=page_code).update(
            component_key=component_key,
        )


class Migration(migrations.Migration):

    dependencies = [
        ("rbac", "0002_alter_rolepage_table_alter_rolepermission_table"),
    ]

    operations = [
        migrations.AddField(
            model_name="page",
            name="component_key",
            field=models.CharField(
                blank=True,
                help_text=(
                    "前端组件注册表使用的标识，不保存Vue文件路径。"
                ),
                max_length=100,
                null=True,
                verbose_name="前端组件标识",
            ),
        ),
        migrations.RunPython(
            fill_system_component_keys,
            migrations.RunPython.noop,
        ),
    ]
