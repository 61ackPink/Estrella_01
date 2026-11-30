"""
-*- coding: utf-8 -*-
@File  : warehouse_query_service.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 按已保存的连接读取账号开通的仓库
"""

from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.services.connection_access import (
    build_yuancang_adapter,
    connection_is_current,
    get_active_connection,
)


def list_connection_warehouses(connection_id):
    """查询当前连接的可用仓库，返回可供配置页选择的清单。"""
    connection = get_active_connection(connection_id)
    warehouses = build_yuancang_adapter(connection).list_warehouses()
    if not connection_is_current(connection):
        raise ConnectionServiceError("connection_changed", "查询期间连接已变更，请重新读取仓库。")
    return warehouses
