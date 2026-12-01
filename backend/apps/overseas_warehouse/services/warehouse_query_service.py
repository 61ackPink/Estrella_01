"""
-*- coding: utf-8 -*-
@File  : warehouse_query_service.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 按连接实时查仓，并让库存查询复用刚刚查过的仓库清单
"""

from django.core.cache import cache

from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.models import DisabledWarehouse
from apps.overseas_warehouse.services.connection_access import (
    build_provider_adapter,
    connection_cache_key,
    connection_is_current,
    get_active_connection,
)


STOCK_WAREHOUSE_LIST_CACHE_SECONDS = 10


def list_connection_warehouses(connection_id, *, remember_for_stock=False):
    """实时查当前账号开通的仓；库存选仓完成后可短时留给库存查询使用。"""
    connection = get_active_connection(connection_id)
    # 哪些仓已经开通由服务商账号决定，本地只管这些仓是否在库存页显示。
    warehouses = build_provider_adapter(connection).list_warehouses()
    if not connection_is_current(connection):
        raise ConnectionServiceError("connection_changed", "查询期间连接已变更，请重新读取仓库。")
    if remember_for_stock:
        # 只记服务商开通的仓。本地仓库开关随时能改，读取时要查当前设置。
        cache.set(_stock_warehouse_cache_key(connection), warehouses, timeout=STOCK_WAREHOUSE_LIST_CACHE_SECONDS)
    # 一次取完这个账号的禁用设置。详情仍显示所有仓库，让管理员能重新启用。
    disabled_codes = set(DisabledWarehouse.objects.filter(connection=connection).values_list("warehouse_code", flat=True))
    return [
        {**warehouse, "is_active": warehouse["warehouse_code"].casefold() not in disabled_codes}
        for warehouse in warehouses
    ]


def list_warehouses_for_stock(connection, adapter):
    """库存查询优先用刚选仓时的清单，过期或没有选仓请求时实时查。"""
    warehouses = cache.get(_stock_warehouse_cache_key(connection))
    if warehouses is None:
        return adapter.list_warehouses()
    return warehouses


def _stock_warehouse_cache_key(connection):
    """不同账号、服务商和换密前后的开仓清单不能混用。"""
    return f"inventory:warehouses:{connection.provider_code}:{connection_cache_key(connection)}"
