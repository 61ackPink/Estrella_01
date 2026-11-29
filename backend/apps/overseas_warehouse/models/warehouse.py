"""
-*- coding: utf-8 -*-
@File  : warehouse.py
@Author: 61ackPink
@Time  : 2026/11/29
@Desc  : 海外仓登记、站点绑定及启停
"""

from django.core.exceptions import ValidationError
from django.db import models

from apps.overseas_warehouse.models.connection import InventoryConnection
from apps.overseas_warehouse.models.site import InventorySite


class InventoryStockSource(models.Model):
    """某个 ERP 账号下的一个仓库，可手工关联到平台站点。"""

    connection = models.ForeignKey(
        InventoryConnection, verbose_name="所属连接", on_delete=models.PROTECT,
        related_name="stock_sources",
    )
    site = models.ForeignKey(
        InventorySite, verbose_name="关联站点", on_delete=models.PROTECT,
        related_name="stock_sources", null=True, blank=True,
    )
    warehouse_code = models.CharField("ERP 仓库编码", max_length=100)
    external_site_code = models.CharField("ERP 站点编码", max_length=100, blank=True)
    is_active = models.BooleanField("启用状态", default=True)
    refresh_token = models.UUIDField("刷新标记", null=True, editable=False)
    refresh_blocked_until = models.DateTimeField("刷新保护截止时间", null=True, editable=False)
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        # 文件归海外仓，Django 仍用原登记，现有表和外键可以接着用。
        app_label = "inventory"
        db_table = "inventory_stock_source"
        verbose_name = "库存来源"
        verbose_name_plural = verbose_name
        constraints = [
            models.UniqueConstraint(
                fields=["connection", "warehouse_code"],
                name="inventory_source_connection_warehouse_uniq",
            ),
        ]

    def clean(self):
        super().clean()
        # 同名仓库可能属于不同账号，绑定时要核对服务商。
        connection = getattr(self, "connection", None)
        site = getattr(self, "site", None)
        if connection and site and connection.provider_id != site.provider_id:
            raise ValidationError({"site": "关联站点与连接必须属于同一个服务商。"})
