"""
-*- coding: utf-8 -*-
@File  : warehouse_visibility_service.py
@Author: 61ackPink
@Time  : 2026/12/01
@Desc  : 保存仓库启停设置
"""

from django.db import transaction

from apps.audit.services import create_operation_log
from apps.overseas_warehouse.models import DisabledWarehouse
from apps.overseas_warehouse.services.connection_access import get_active_connection
from apps.overseas_warehouse.services.warehouse_query_service import get_synced_warehouse


@transaction.atomic
def set_warehouse_status(*, connection_id, warehouse_code, is_active, operator, audit_context):
    """用本地清单核对仓库，再把开关变化和成功日志一起保存。"""
    # 同步、换密和改开关都先锁连接，防止有人撤仓时另一个请求仍改到旧仓。
    connection = get_active_connection(connection_id, for_update=True)
    warehouse = get_synced_warehouse(connection, warehouse_code)
    settings = DisabledWarehouse.objects.filter(connection=connection, warehouse_code=warehouse.warehouse_code_key)
    was_active = not settings.exists()
    if was_active != is_active:
        # 没有禁用记录就默认启用。新开通的仓因此无需先保存任何设置。
        if is_active:
            settings.delete()
        else:
            DisabledWarehouse.objects.create(connection=connection, warehouse_code=warehouse.warehouse_code_key)
        create_operation_log(
            operator=operator, module="overseas_warehouse",
            action="overseas_warehouse_warehouses.change_status", action_name="修改海外仓仓库状态",
            target_type="overseas_warehouse_connection", target_id=connection.pk,
            target_name=warehouse.name or warehouse.warehouse_code,
            changes={"warehouse_code": warehouse.warehouse_code, "is_active": {"before": was_active, "after": is_active}},
            audit_context=audit_context,
        )
    return {"warehouse_code": warehouse.warehouse_code, "is_active": is_active}
