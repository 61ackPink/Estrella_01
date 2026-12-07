"""
-*- coding: utf-8 -*-
@File  : warehouse.py
@Author: 61ackPink
@Time : 2026/12/7 17:45
@Desc : 仓库模型
"""
from django.db import models


class Warehouse(models.Model):
    """保存一条第三方连接下的仓库资料。"""

    connection = models.ForeignKey(
        "integrations.IntegrationConnection",
        on_delete=models.PROTECT,
        related_name="warehouses",
        verbose_name="所属连接",
    )
    warehouse_code = models.CharField("仓库编码", max_length=100)
    name = models.CharField("仓库名称", max_length=255, null=True, blank=True)
    site_code = models.CharField("站点编码", max_length=100, null=True, blank=True)
    is_enabled = models.BooleanField("是否启用", default=True)

    class Meta:
        db_table = "warehouse_catalog"
        verbose_name = "仓库"
        verbose_name_plural = verbose_name
        constraints = [
            models.UniqueConstraint(
                fields=["connection", "warehouse_code"],
                name="wh_connection_code_uniq",
            ),
        ]