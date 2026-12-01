"""
-*- coding: utf-8 -*-
@File  : warehouse_query_service.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 按已保存的连接读取账号开通的仓库
"""

from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.models import DisabledWarehouse
from apps.overseas_warehouse.services.connection_access import (
    build_yuancang_adapter,
    connection_is_current,
    get_active_connection,
)


def list_connection_warehouses(connection_id):
    """查询当前账号开通的全部仓库，供配置页浏览和选仓。"""
    connection = get_active_connection(connection_id)
    # 账号能访问哪些仓由 ERP 决定。本地绑定与是否展示仓库无关。
    warehouses = build_yuancang_adapter(connection).list_warehouses()
    if not connection_is_current(connection):
        raise ConnectionServiceError("connection_changed", "查询期间连接已变更，请重新读取仓库。")
    # 一次取完这个账号的禁用设置。详情仍显示所有仓库，让管理员能重新启用。
    disabled_codes = set(DisabledWarehouse.objects.filter(connection=connection).values_list("warehouse_code", flat=True))
    return [
        {**warehouse, "is_active": warehouse["warehouse_code"].casefold() not in disabled_codes}
        for warehouse in warehouses
    ]
