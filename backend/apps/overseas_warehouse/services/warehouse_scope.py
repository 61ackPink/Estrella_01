"""
-*- coding: utf-8 -*-
@File  : warehouse_scope.py
@Author: 61ackPink
@Time  : 2026/11/29
@Desc  : 确定哪些海外仓可供查询
"""

from django.db.models import F, Q

from apps.overseas_warehouse.models import InventoryStockSource


def visible_stock_sources():
    """排除停用的仓库、账号、服务商和站点，以及绑错服务商的站点。"""
    return InventoryStockSource.objects.filter(
        is_active=True,
        connection__is_active=True,
        connection__provider__is_active=True,
    ).filter(
        Q(site__isnull=True)
        | Q(site__is_active=True, site__provider_id=F("connection__provider_id")),
    ).exclude(warehouse_code="").select_related(
        "connection",
    ).order_by("connection__provider_id", "warehouse_code", "id")
