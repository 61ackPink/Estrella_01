"""
-*- coding: utf-8 -*-
@File  : connection_warehouse.py
@Author: 61ackPink
@Time  : 2026/12/01
@Desc  : 保存连接最近同步到的服务商仓库
"""

from django.db import models

from apps.overseas_warehouse.models.connection import OverseasWarehouseConnection


class ConnectionWarehouse(models.Model):
    """记录某条连接在服务商开通的仓库。"""

    connection = models.ForeignKey(
        OverseasWarehouseConnection, on_delete=models.CASCADE, related_name="synced_warehouses", verbose_name="海外仓连接",
    )
    warehouse_code = models.CharField("服务商仓库编码", max_length=100)
    # 保留服务商原编码用于请求，另存不区分大小写的键，让同步和现有仓库开关使用同一套比较规则。
    warehouse_code_key = models.CharField("仓库编码比较键", max_length=100)
    name = models.CharField("仓库名称", max_length=200, null=True, blank=True)
    site_code = models.CharField("站点编码", max_length=100, null=True, blank=True)
    # 只表示服务商是否仍然开通。本地管理员的开关由 DisabledWarehouse 保存。
    is_available = models.BooleanField("服务商已开通", default=True)

    class Meta:
        db_table = "overseas_warehouse_connection_warehouse"
        verbose_name = "海外仓同步仓库"
        verbose_name_plural = verbose_name
        ordering = ["warehouse_code", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["connection", "warehouse_code_key"], name="ow_synced_warehouse_code_uniq",
            ),
        ]

    def __str__(self):
        """调试时同时显示连接编号和仓库编码，方便分辨不同账号的同编码仓。"""
        return f"{self.connection_id}/{self.warehouse_code}"
