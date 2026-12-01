"""
-*- coding: utf-8 -*-
@File  : warehouse_visibility_service.py
@Author: 61ackPink
@Time  : 2026/12/01
@Desc  : 保存仓库启停设置
"""

from django.db import transaction

from apps.audit.services import create_operation_log
from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.models import DisabledWarehouse, OverseasWarehouseConnection
from apps.overseas_warehouse.services.connection_access import build_provider_adapter, get_active_connection


def set_warehouse_status(*, connection_id, warehouse_code, is_active, operator, audit_context):
    """先确认仓库属于当前账号，再保存管理员要求的启用状态。"""
    connection = get_active_connection(connection_id)
    # 先等 ERP 返回，再锁数据库里的连接，避免查询慢时卡住配置修改。
    warehouses = build_provider_adapter(connection).list_warehouses()
    warehouse = next((row for row in warehouses if row["warehouse_code"] == warehouse_code), None)
    if warehouse is None:
        raise ConnectionServiceError(
            "warehouse_not_available", "该连接未开通所选仓库，请重新读取仓库清单。",
        )
    return _save_status(connection, warehouse, is_active, operator, audit_context)


@transaction.atomic
def _save_status(connection, warehouse, is_active, operator, audit_context):
    """锁住连接核对凭据版本，并将状态变化和成功日志一起提交。"""
    current = OverseasWarehouseConnection.objects.select_for_update().filter(pk=connection.pk).first()
    if current is None or not current.is_active or current.credential_ciphertext != connection.credential_ciphertext:
        raise ConnectionServiceError("connection_changed", "设置期间连接已变更，请重新读取仓库。")

    code = warehouse["warehouse_code"]
    # 元仓清单按不区分大小写检查重码。存同样的比较键，避免大小写变化后丢失禁用设置。
    code_key = code.casefold()
    if len(code_key) > 100:
        raise ConnectionServiceError("yc_invalid_response", "元仓仓库编码超出允许长度。")
    settings = DisabledWarehouse.objects.filter(connection=current, warehouse_code=code_key)
    was_active = not settings.exists()
    if was_active != is_active:
        # 没有禁用记录就默认启用。新开通的仓因此无需先保存任何设置。
        if is_active:
            settings.delete()
        else:
            DisabledWarehouse.objects.create(connection=current, warehouse_code=code_key)
        create_operation_log(
            operator=operator, module="overseas_warehouse",
            action="overseas_warehouse_warehouses.change_status", action_name="修改海外仓仓库状态",
            target_type="overseas_warehouse_connection", target_id=current.pk,
            target_name=warehouse["name"] or code,
            changes={"warehouse_code": code, "is_active": {"before": was_active, "after": is_active}},
            audit_context=audit_context,
        )
    return {"warehouse_code": code, "is_active": is_active}
