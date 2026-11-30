"""
-*- coding: utf-8 -*-
@File  : __init__.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 导出海外仓接入模型
"""

from apps.overseas_warehouse.models.connection import OverseasWarehouseConnection
from apps.overseas_warehouse.models.warehouse_binding import OverseasWarehouseBinding


__all__ = ["OverseasWarehouseBinding", "OverseasWarehouseConnection"]
