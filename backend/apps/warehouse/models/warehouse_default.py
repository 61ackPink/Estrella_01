"""
-*- coding: utf-8 -*-
@File  : warehouse_default.py
@Author: 61ackPink
@Time : 2026/12/8
@Desc : 默认仓库模型
"""

from django.db import models


class WarehouseDefault(models.Model):
    """保存每条第三方连接的默认仓库。"""

    connection = models.OneToOneField(
        "integrations.IntegrationConnection",
        on_delete=models.CASCADE,
        related_name="warehouse_default",
        verbose_name="所属连接",
    )
    default_warehouse = models.ForeignKey(
        "warehouse.Warehouse",
        on_delete=models.PROTECT,
        related_name="default_settings",
        verbose_name="默认仓库",
        null=True,
        blank=True,
    )

    class Meta:
        db_table = "warehouse_defaults"
        verbose_name = "默认仓库设置"
        verbose_name_plural = verbose_name
