"""
-*- coding: utf-8 -*-
@File  : warehouse_visibility.py
@Author: 61ackPink
@Time  : 2026/12/01
@Desc  : 保存管理员手动禁用的仓库
"""

from django.db import models


class DisabledWarehouse(models.Model):
    """一条记录表示某个账号下的一个仓库被手动禁用。"""

    # 这里只是连接自己的显示设置，删连接时跟着清理，不占用旧绑定的删除保护。
    connection = models.ForeignKey(
        "overseas_warehouse.OverseasWarehouseConnection",
        on_delete=models.CASCADE,
        related_name="disabled_warehouses",
        verbose_name="海外仓连接",
    )
    warehouse_code = models.CharField("ERP 仓库编码", max_length=100)

    class Meta:
        db_table = "overseas_warehouse_disabled_warehouse"
        constraints = [
            models.UniqueConstraint(
                fields=["connection", "warehouse_code"],
                name="ow_disabled_connection_code_uniq",
            ),
        ]
