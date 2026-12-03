"""
-*- coding: utf-8 -*-
@File  : 0005_remove_warehouse_binding.py
@Author: 61ackPink
@Time  : 2026/12/01
@Desc  : 移除已退出业务流程的旧仓库绑定表
"""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("overseas_warehouse", "0004_inventory_defaults")]

    # 选仓直接读账号下开通的仓库。旧绑定表只剩连接删除保护，可以整表移除。
    # 历史操作日志在独立的表里，仍可查看。
    operations = [migrations.DeleteModel(name="OverseasWarehouseBinding")]
