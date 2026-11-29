"""
-*- coding: utf-8 -*-
@File  : 0011_archive_product_mapping.py
@Author: 61ackPink
@Time  : 2026/11/29
@Desc  : 保留历史商品编号，解除库存映射对商品删除的限制
"""

from django.db import migrations, models
from django.db.models import Exists, OuterRef


def check_products_before_restore(apps, schema_editor):
    alias = schema_editor.connection.alias
    products = apps.get_model("products", "Product").objects.using(alias)
    mappings = apps.get_model("inventory", "InventoryProductMapping").objects.using(alias)
    missing_products = mappings.filter(~Exists(products.filter(pk=OuterRef("historical_product_id"))))
    if missing_products.exists():
        raise RuntimeError("旧映射对应的内部商品已被删除，无法恢复库存映射外键。")


class Migration(migrations.Migration):
    dependencies = [("inventory", "0010_stock_source_is_active")]
    operations = [
        # 原表、列名和唯一约束继续用。只有 Django 中的字段名改成历史商品编号。
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.AlterField(
                    model_name="inventoryproductmapping",
                    name="product",
                    field=models.BigIntegerField("历史内部商品编号", db_column="product_id", db_index=True),
                ),
            ],
            state_operations=[
                migrations.RemoveConstraint(
                    model_name="inventoryproductmapping", name="inventory_mapping_site_product_uniq",
                ),
                migrations.RenameField(
                    model_name="inventoryproductmapping", old_name="product", new_name="historical_product_id",
                ),
                migrations.AlterField(
                    model_name="inventoryproductmapping",
                    name="historical_product_id",
                    field=models.BigIntegerField("历史内部商品编号", db_column="product_id", db_index=True),
                ),
                migrations.AddConstraint(
                    model_name="inventoryproductmapping",
                    constraint=models.UniqueConstraint(
                        fields=("site", "historical_product_id"), name="inventory_mapping_site_product_uniq",
                    ),
                ),
            ],
        ),
        migrations.RunPython(migrations.RunPython.noop, check_products_before_restore),
    ]
