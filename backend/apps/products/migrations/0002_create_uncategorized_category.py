"""
-*- coding: utf-8 -*-
@File  : 0002_create_uncategorized_category.py
@Author: 61ackPink
@Time  : 2026/11/20
@Desc  : 创建商品系统默认“未分类”
"""

from django.db import migrations


def create_uncategorized_category(apps, schema_editor):
    """幂等创建稳定系统分类，不依赖固定数字主键。"""
    ProductCategory = apps.get_model(
        "products",
        "ProductCategory",
    )
    ProductCategory.objects.update_or_create(
        code="uncategorized",
        defaults={
            "name": "未分类",
            "description": "商品未选择其他分类时使用的系统分类。",
            "sort_order": 0,
            "is_system": True,
            "is_active": True,
        },
    )


class Migration(migrations.Migration):

    dependencies = [
        ("products", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(
            create_uncategorized_category,
            migrations.RunPython.noop,
        ),
    ]
