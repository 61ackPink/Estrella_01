"""
-*- coding: utf-8 -*-
@File  : warehouse.py
@Author: 61ackPink
@Time  : 2026/11/28
@Desc  : 库存模块使用的 ERP 仓库清单字段
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class WarehouseRecord:
    """一个 ERP 账号可访问的仓库，只保留登记和分组需要的字段。"""

    warehouse_code: str
    site_code: str
    name: str
