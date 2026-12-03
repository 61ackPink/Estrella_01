"""
-*- coding: utf-8 -*-
@File  : 0004_inventory_defaults.py
@Author: 61ackPink
@Time  : 2026/12/01
@Desc  : 保存库存页的默认账号、地区和仓库
"""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("overseas_warehouse", "0003_disabled_warehouse")]

    operations = [
        migrations.AddField(
            model_name="overseaswarehouseconnection",
            name="default_site_code",
            field=models.CharField(blank=True, max_length=100, null=True, verbose_name="默认地区编码"),
        ),
        migrations.AddField(
            model_name="overseaswarehouseconnection",
            name="default_warehouse_code",
            field=models.CharField(blank=True, max_length=100, null=True, verbose_name="默认仓库编码"),
        ),
        migrations.CreateModel(
            name="InventoryDefaults",
            fields=[
                ("id", models.PositiveSmallIntegerField(default=1, editable=False, primary_key=True, serialize=False)),
                ("default_connection", models.ForeignKey(
                    blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                    related_name="+", to="overseas_warehouse.overseaswarehouseconnection",
                    verbose_name="默认连接",
                )),
            ],
            options={
                "db_table": "overseas_warehouse_inventory_defaults",
                "constraints": [models.CheckConstraint(
                    condition=models.Q(id=1), name="ow_inventory_defaults_single_row",
                )],
            },
        ),
    ]
