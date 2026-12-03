"""
-*- coding: utf-8 -*-
@File  : warehouse_sync_service.py
@Author: 61ackPink
@Time  : 2026/12/01
@Desc  : 按海外仓连接同步服务商开通的仓库
"""

from django.db import transaction
from django.utils import timezone

from apps.audit.services import create_operation_log
from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.models import OverseasWarehouseConnection
from apps.overseas_warehouse.services.connection_access import build_provider_adapter, get_active_connection


def sync_connection_warehouses(*, connection_id, operator, audit_context):
    """先取回完整仓库清单，再保存到对应连接，返回本次同步的时间和数量。"""
    connection = get_active_connection(connection_id)
    # 服务商可能很慢，等它返回时先别锁数据库里的连接。
    warehouses = build_provider_adapter(connection).list_warehouses()
    warehouse_rows = _warehouse_rows_by_code(warehouses)
    return _save_warehouse_list(connection, warehouse_rows, operator, audit_context)


def _warehouse_rows_by_code(warehouses):
    """按仓库编码整理要写入的资料，字段存不下时整份清单都不保存。"""
    rows = {}
    for warehouse in warehouses:
        code = warehouse["warehouse_code"]
        code_key = code.casefold()
        if code_key in rows or len(code_key) > 100 or len(code) > 100 or (
            len(warehouse["name"] or "") > 200 or len(warehouse["site_code"] or "") > 100
        ):
            raise ConnectionServiceError("warehouse_sync_invalid_list", "服务商仓库资料格式不正确，无法同步。")
        rows[code_key] = warehouse
    return rows


@transaction.atomic
def _save_warehouse_list(connection, warehouse_rows, operator, audit_context):
    """锁住连接后更新清单，最近同步时间和成功日志跟着一起提交。"""
    current = OverseasWarehouseConnection.objects.select_for_update().filter(pk=connection.pk).first()
    if current is None or not current.is_active or current.credential_ciphertext != connection.credential_ciphertext:
        raise ConnectionServiceError("connection_changed", "同步期间连接已变更，请重新同步。")
    # 两次同步可能同时向服务商查仓，不让后返回的旧请求覆盖刚写好的清单。
    if current.warehouses_synced_at != connection.warehouses_synced_at:
        raise ConnectionServiceError("warehouse_sync_conflict", "该连接的仓库清单已被更新，请刷新查看。")

    for code_key, warehouse in warehouse_rows.items():
        current.synced_warehouses.update_or_create(
            warehouse_code_key=code_key, defaults={**warehouse, "is_available": True},
        )
    # 只有拿到有效清单才标记撤仓。服务商重新开通时会恢复可用，本地启停设置单独保留。
    removed_count = current.synced_warehouses.filter(is_available=True).exclude(
        warehouse_code_key__in=warehouse_rows,
    ).update(is_available=False)

    current.warehouses_synced_at = timezone.now()
    current.save(update_fields=["warehouses_synced_at"])
    create_operation_log(
        operator=operator, module="overseas_warehouse",
        action="overseas_warehouse_connections.sync_warehouses", action_name="同步海外仓仓库",
        target_type="overseas_warehouse_connection", target_id=current.pk, target_name=current.name,
        changes={"warehouse_count": len(warehouse_rows), "removed_warehouse_count": removed_count},
        audit_context=audit_context,
    )
    return {"synced_at": timezone.localtime(current.warehouses_synced_at).isoformat(), "warehouse_count": len(warehouse_rows)}
