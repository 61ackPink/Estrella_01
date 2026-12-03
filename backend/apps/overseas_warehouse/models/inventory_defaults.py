"""
-*- coding: utf-8 -*-
@File  : inventory_defaults.py
@Author: 61ackPink
@Time  : 2026/12/01
@Desc  : 保存平台在库存页优先使用的账号
"""

from django.db import models


class InventoryDefaults(models.Model):
    """平台共用一份库存页默认账号配置。"""

    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    # 默认账号是偏好。删除账号后清掉默认值，让用户重新选择。
    default_connection = models.ForeignKey(
        "overseas_warehouse.OverseasWarehouseConnection",
        on_delete=models.SET_NULL,
        related_name="+",
        null=True,
        blank=True,
        verbose_name="默认连接",
    )

    class Meta:
        db_table = "overseas_warehouse_inventory_defaults"
        constraints = [
            models.CheckConstraint(condition=models.Q(id=1), name="ow_inventory_defaults_single_row"),
        ]
