"""
-*- coding: utf-8 -*-
@File  : stock_options_service.py
@Author: 61ackPink
@Time  : 2026/12/01
@Desc  : 给库存页准备可选账号、仓库和默认值
"""

from apps.overseas_warehouse.models import OverseasWarehouseConnection
from apps.overseas_warehouse.services.inventory_defaults_service import read_connection_defaults, read_inventory_defaults
from apps.overseas_warehouse.services.warehouse_query_service import read_connection_warehouses


def list_stock_connections():
    """只读本地启用账号，避免打开页面时同时请求所有服务商。"""
    connections = list(OverseasWarehouseConnection.objects.filter(is_active=True).values(
        "id", "name", "provider_code",
    ))
    saved_id = read_inventory_defaults()["default_connection_id"]
    selected_id = None
    if saved_id is not None:
        # 默认账号已停用时让用户重新选，避免悄悄跳到另一个账号。
        if any(row["id"] == saved_id for row in connections):
            selected_id = saved_id
    elif len(connections) == 1:
        selected_id = connections[0]["id"]
    return {"connections": connections, "default_connection_id": selected_id}


def list_stock_warehouses(connection_id):
    """从本地清单挑出库存页可选的仓，再核对默认值。"""
    catalog = read_connection_warehouses(connection_id)
    warehouses = [
        {
            "warehouse_code": row["warehouse_code"],
            "name": row["name"],
            "site_code": row["site_code"],
        }
        for row in catalog["warehouses"] if row["is_active"]
    ]
    defaults = _resolve_warehouse_defaults(warehouses, read_connection_defaults(connection_id))
    return {"connection_id": connection_id, "warehouses": warehouses, "synced_at": catalog["synced_at"], **defaults}


def _resolve_warehouse_defaults(warehouses, saved):
    """从当前清单找可用默认仓，旧默认失效时交给用户选择。"""
    site_code = saved["default_site_code"]
    warehouse_code = saved["default_warehouse_code"]
    if site_code is not None:
        candidates = [row for row in warehouses if row["site_code"] == site_code]
        if not candidates:
            return {"default_site_code": None, "default_warehouse_code": None}
    else:
        candidates = warehouses
        sites = {row["site_code"] for row in candidates}
        if len(sites) == 1:
            site_code = next(iter(sites))

    if warehouse_code is not None:
        if not any(row["warehouse_code"] == warehouse_code for row in candidates):
            warehouse_code = None
    elif len(candidates) == 1:
        # 没设默认仓而且只有一个可选项时，可以直接查，不需要再点一次。
        warehouse_code = candidates[0]["warehouse_code"]

    return {"default_site_code": site_code, "default_warehouse_code": warehouse_code}
