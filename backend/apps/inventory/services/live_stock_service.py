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


def read_warehouse_stock_page(*, connection_id, warehouse_code, page, page_size):
    """确认仓库归属和启用状态，只读取用户请求的那一页。"""
    connection = get_active_connection(connection_id)
    _require_warehouse_enabled(connection_id, warehouse_code)
    adapter = build_yuancang_adapter(connection)
    warehouse = next(
        (row for row in adapter.list_warehouses() if row["warehouse_code"] == warehouse_code), None,
    )
    if warehouse is None:
        raise ConnectionServiceError("warehouse_not_available", "该账号未开通所选仓库，请重新选择。")

    # 仓库归属由 ERP 清单确认。清单和库存共用同一个适配器及其 Token。
    stock_page = adapter.read_stock_page(
        warehouse_code=warehouse_code, site_code=warehouse["site_code"], page=page, page_size=page_size,
    )
    # 等 ERP 时如果管理员停用仓库或更换凭据，不能继续把旧结果发给页面。
    if not connection_is_current(connection):
        raise ConnectionServiceError("connection_changed", "查询期间连接已变更，请重新选择仓库。")
    _require_warehouse_enabled(connection_id, warehouse_code)
    # 库存实时变化，点下一页时末页可能已经提前。和项目通用分页一样，越界返回 404。
    # 空仓的第一页仍然有效，前端可以正常显示空列表。
    if page > stock_page["total_pages"]:
        raise ConnectionServiceError("stock_page_out_of_range", "库存页码超过当前范围，请返回第一页重查。")
    return {
        "connection_id": connection_id,
        "warehouse": warehouse,
        "fetched_at": timezone.localtime().isoformat(),
        **stock_page,
    }


def _require_warehouse_enabled(connection_id, warehouse_code):
    """按连接分别检查仓库开关，禁用设置不能靠直接调用库存接口绕过。"""
    if DisabledWarehouse.objects.filter(connection_id=connection_id, warehouse_code=warehouse_code.casefold()).exists():
        raise ConnectionServiceError("warehouse_inactive", "该仓库已停用，请选择其他仓库。")
