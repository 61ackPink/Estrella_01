"""
-*- coding: utf-8 -*-
@File  : 0002_remove_stock_source_refresh_fields.py
@Author: 61ackPink
@Time  : 2026/11/29
@Desc  : 删除停用刷新流程留下的两个仓库字段
"""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("inventory", "0001_warehouse_configuration")]
    operations = [
        migrations.RemoveField(model_name="inventorystocksource", name="refresh_token"),
        migrations.RemoveField(model_name="inventorystocksource", name="refresh_blocked_until"),
    ]
