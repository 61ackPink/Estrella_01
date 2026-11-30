"""
-*- coding: utf-8 -*-
@File  : 0002_warehouse_binding.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 建立仓库绑定表，保护仓库正在使用的连接
"""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("overseas_warehouse", "0001_initial")]

    operations = [
        migrations.CreateModel(
            name="OverseasWarehouseBinding",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("warehouse_code", models.CharField(max_length=100, verbose_name="ERP 仓库编码")),
                ("warehouse_name", models.CharField(blank=True, max_length=200, null=True, verbose_name="ERP 仓库名称")),
                ("site_code", models.CharField(blank=True, max_length=100, null=True, verbose_name="ERP 站点编码")),
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="创建时间")),
                ("connection", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="warehouse_bindings",
                    to="overseas_warehouse.overseaswarehouseconnection",
                    verbose_name="海外仓连接",
                )),
            ],
            options={
                "db_table": "overseas_warehouse_binding",
                "verbose_name": "海外仓仓库绑定",
                "verbose_name_plural": "海外仓仓库绑定",
                "ordering": ["warehouse_code", "id"],
                "constraints": [models.UniqueConstraint(
                    fields=("connection", "warehouse_code"),
                    name="ow_binding_connection_warehouse_uniq",
                )],
            },
        ),
    ]
