"""
-*- coding: utf-8 -*-
@File  : warehouse_query_service.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 从本地同步清单读取账号的仓库和启用状态
"""

from django.utils import timezone

from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.models import DisabledWarehouse
from apps.overseas_warehouse.services.connection_access import connection_is_current, get_active_connection


def read_connection_warehouses(connection_id):
    """读取配置和库存选仓共用的本地清单，附上最近成功的同步时间。"""
    connection = get_active_connection(connection_id)
    synced_at = connection.warehouses_synced_at
    warehouses = list_synced_warehouses(connection) if synced_at is not None else []
    # 查询过程中若换密或完成了一次同步，前面的时间和清单可能来自两次结果。
    if not connection_is_current(connection, check_warehouse_catalog=True):
        raise ConnectionServiceError("connection_changed", "查询期间连接或仓库清单已变更，请重新读取仓库。")
    return {
        "warehouses": warehouses,
        "synced_at": timezone.localtime(synced_at).isoformat() if synced_at is not None else None,
    }


def list_synced_warehouses(connection):
    """返回本地仍开通的仓，让管理员也能看到已禁用的仓。"""
    disabled = set(DisabledWarehouse.objects.filter(connection=connection).values_list("warehouse_code", flat=True))
    return [
        {
            "warehouse_code": warehouse.warehouse_code,
            "name": warehouse.name,
            "site_code": warehouse.site_code,
            "is_active": warehouse.warehouse_code_key not in disabled,
        }
        for warehouse in connection.synced_warehouses.filter(is_available=True)
    ]


def require_warehouse_catalog(connection):
    """有成功同步时间才表示清单可信，真空仓和从未同步要区分。"""
    if connection.warehouses_synced_at is None:
        raise ConnectionServiceError("warehouse_catalog_not_synced", "请先同步这条连接的仓库清单。")


def get_synced_warehouse(connection, warehouse_code):
    """按账号查服务商仍开通的仓，找不到时让用户先同步或重新选仓。"""
    require_warehouse_catalog(connection)
    warehouse = connection.synced_warehouses.filter(
        warehouse_code_key=warehouse_code.casefold(), is_available=True,
    ).first()
    # 比较键供数据库查找，库存和开关接口仍用清单返回的原编码。
    if warehouse is None or warehouse.warehouse_code != warehouse_code:
        raise ConnectionServiceError("warehouse_not_available", "该账号未开通所选仓库，请同步或重新选择。")
    return warehouse
