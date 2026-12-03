"""
-*- coding: utf-8 -*-
@File  : 0003_disabled_warehouse.py
@Author: 61ackPink
@Time  : 2026/12/01
@Desc  : 建立仓库禁用设置表
"""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("overseas_warehouse", "0002_warehouse_binding")]

    operations = [
        migrations.CreateModel(
            name="DisabledWarehouse",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("warehouse_code", models.CharField(max_length=100, verbose_name="ERP 仓库编码")),
                ("connection", models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name="disabled_warehouses",
                    to="overseas_warehouse.overseaswarehouseconnection",
                    verbose_name="海外仓连接",
                )),
            ],
            options={
                "db_table": "overseas_warehouse_disabled_warehouse",
                "constraints": [models.UniqueConstraint(
                    fields=("connection", "warehouse_code"),
                    name="ow_disabled_connection_code_uniq",
                )],
            },
        ),
    ]
