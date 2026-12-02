"""
-*- coding: utf-8 -*-
@File  : product_detail_service.py
@Author: 61ackPink
@Time  : 2026/12/02
@Desc  : 通过库存页选中的连接读取 ERP 商品详情
"""

from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.services.connection_access import (
    build_provider_adapter,
    connection_is_current,
    get_active_connection,
)


def read_inventory_product_detail(connection_id, customer_sku):
    """按前端选中的连接查商品资料，当前仓的库存由列表行提供。"""
    connection = get_active_connection(connection_id)
    adapter = build_provider_adapter(connection)
    try:
        product = adapter.fetch_product_detail(customer_sku)
    except ConnectionServiceError:
        _require_current_connection(connection)
        raise
    _require_current_connection(connection)
    return product


def _require_current_connection(connection):
    """等元仓响应时连接可能停用或换密，旧账号的结果要丢弃。"""
    if not connection_is_current(connection):
        raise ConnectionServiceError("connection_changed", "查询期间海外仓连接已变更，请重新打开商品详情。")
