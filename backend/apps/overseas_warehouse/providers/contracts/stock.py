"""
-*- coding: utf-8 -*-
@File  : stock.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 库存模块从各家 ERP 读取库存时使用的字段
"""

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class StockRecord:
    """一条 ERP 库存记录。没返回的数量用 None，真实的零仍是零。"""

    warehouse_code: str
    site_code: str | None
    external_sku: str
    total: Decimal | None
    available: Decimal | None
    waiting_for_shelf: Decimal | None
    preparing: Decimal | None
    transferring: Decimal | None
    product_name: str | None = None
    image_url: str | None = None


@dataclass(frozen=True)
class StockPage:
    """一次 ERP 库存分页的明细和总条数。"""

    items: tuple[StockRecord, ...]
    count: int
