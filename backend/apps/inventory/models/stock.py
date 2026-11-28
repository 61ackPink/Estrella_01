"""
-*- coding: utf-8 -*-
@File  : stock.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 仓库库存来源、库存快照与明细模型
"""

from django.core.exceptions import ValidationError
from django.db import models

from apps.inventory.models.connection import InventoryConnection
from apps.inventory.models.site import InventorySite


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


class InventoryStockSnapshot(models.Model):
    """留下一次完整仓库读取的结果，后续刷新失败时可以使用。"""

    source = models.ForeignKey(
        InventoryStockSource, verbose_name="库存来源", on_delete=models.PROTECT,
        related_name="snapshots",
    )
    fetched_at = models.DateTimeField("完整读取时间")
    account_fingerprint = models.CharField("账号识别标记", max_length=64, blank=True, default="")
    last_fallback_at = models.DateTimeField("最后一次回退时间", null=True, editable=False)
    last_fallback_code = models.CharField("最后一次回退原因", max_length=64, blank=True, editable=False)
    created_at = models.DateTimeField("入库时间", auto_now_add=True)

    class Meta:
        db_table = "inventory_stock_snapshot"
        verbose_name = "库存快照"
        verbose_name_plural = verbose_name
        ordering = ["-fetched_at", "-id"]
        indexes = [
            models.Index(fields=["source", "-fetched_at", "-id"], name="inv_snapshot_source_time_idx"),
        ]


class InventoryStockRecord(models.Model):
    """仓库快照中的一行，保留上游顺序和原始 SKU。"""

    snapshot = models.ForeignKey(
        InventoryStockSnapshot, verbose_name="库存快照", on_delete=models.CASCADE,
        related_name="records",
    )
    # 用行号区分记录。同一个 SKU 有多行时，不能只留最后一行。
    position = models.PositiveIntegerField("快照行号")
    external_sku = models.CharField("ERP 商品 SKU", max_length=200)
    external_site_code = models.CharField("该行 ERP 站点编码", max_length=100, blank=True)
    # 没返回的数量写 NULL，后面汇总时才能和真实的零区分。
    total = models.DecimalField("总库存", max_digits=30, decimal_places=8, null=True, blank=True)
    available = models.DecimalField("可用库存", max_digits=30, decimal_places=8, null=True, blank=True)
    waiting_for_shelf = models.DecimalField("待上架库存", max_digits=30, decimal_places=8, null=True, blank=True)
    preparing = models.DecimalField("备货数量", max_digits=30, decimal_places=8, null=True, blank=True)
    transferring = models.DecimalField("调拨数量", max_digits=30, decimal_places=8, null=True, blank=True)

    class Meta:
        db_table = "inventory_stock_record"
        verbose_name = "库存快照明细"
        verbose_name_plural = verbose_name
        ordering = ["position"]
        constraints = [
            models.UniqueConstraint(
                fields=["snapshot", "position"], name="inventory_record_snapshot_position_uniq",
            ),
        ]
