"""
-*- coding: utf-8 -*-
@File  : product_mapping.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 保存下线前的库存商品映射
"""

from django.db import models

from apps.overseas_warehouse.models.connection import InventoryConnection
from apps.overseas_warehouse.models.site import InventorySite


class InventoryProductMapping(models.Model):
    """保留旧对应表，方便按站点和 SKU 查历史记录。"""

    site = models.ForeignKey(
        InventorySite, verbose_name="平台站点", on_delete=models.PROTECT,
        related_name="product_mappings",
    )
    connection = models.ForeignKey(
        InventoryConnection, verbose_name="来源连接", on_delete=models.PROTECT,
        related_name="product_mappings",
    )
    account_fingerprint = models.CharField("来源账号标记", max_length=64)
    external_sku = models.CharField("ERP 商品 SKU", max_length=200)
    # 用原始 SKU 生成比较标记，避免 MySQL 把仅大小写不同的 SKU 当成同一个。
    external_sku_key = models.CharField("SKU 比较标记", max_length=64)
    # 只存当时的商品编号。以后删除内部商品时，这份历史记录仍在。
    historical_product_id = models.BigIntegerField(
        "历史内部商品编号", db_column="product_id", db_index=True,
    )
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        db_table = "inventory_product_mapping"
        verbose_name = "库存商品映射"
        verbose_name_plural = verbose_name
        ordering = ["site_id", "external_sku", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["site", "external_sku_key"], name="inventory_mapping_site_sku_uniq",
            ),
            models.UniqueConstraint(
                fields=["site", "historical_product_id"], name="inventory_mapping_site_product_uniq",
            ),
        ]
