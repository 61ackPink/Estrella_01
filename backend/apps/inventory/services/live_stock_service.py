"""
-*- coding: utf-8 -*-
@File  : live_stock_service.py
@Author: 61ackPink
@Time  : 2026/12/01
@Desc  : 确认所选仓库可用后读取实时库存
"""

from django.utils import timezone

from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.models import DisabledWarehouse
from apps.overseas_warehouse.services.connection_access import (
    build_yuancang_adapter,
    connection_is_current,
    get_active_connection,
)


FIRST_PAGE_SIZE = 20


def read_warehouse_first_page(*, connection_id, warehouse_code):
    """只读取当前账号下已启用仓库的库存第一页。"""
    connection = get_active_connection(connection_id)
    _require_warehouse_enabled(connection_id, warehouse_code)
    adapter = build_yuancang_adapter(connection)
    warehouse = next(
        (row for row in adapter.list_warehouses() if row["warehouse_code"] == warehouse_code), None,
    )
    if warehouse is None:
        raise ConnectionServiceError("warehouse_not_available", "该账号未开通所选仓库，请重新选择。")

    # 仓库归属由 ERP 清单确认。清单和库存共用同一个适配器及其 Token。
    page = adapter.read_stock_page(
        warehouse_code=warehouse_code, site_code=warehouse["site_code"], page=1, page_size=FIRST_PAGE_SIZE,
    )
    # 等 ERP 时如果管理员停用仓库或更换凭据，不能继续把旧结果发给页面。
    if not connection_is_current(connection):
        raise ConnectionServiceError("connection_changed", "查询期间连接已变更，请重新选择仓库。")
    _require_warehouse_enabled(connection_id, warehouse_code)
    return {
        "connection_id": connection_id,
        "warehouse": warehouse,
        "fetched_at": timezone.localtime().isoformat(),
        **page,
    }


def _require_warehouse_enabled(connection_id, warehouse_code):
    """按连接分别检查仓库开关，禁用设置不能靠直接调用库存接口绕过。"""
    if DisabledWarehouse.objects.filter(connection_id=connection_id, warehouse_code=warehouse_code.casefold()).exists():
        raise ConnectionServiceError("warehouse_inactive", "该仓库已停用，请选择其他仓库。")
