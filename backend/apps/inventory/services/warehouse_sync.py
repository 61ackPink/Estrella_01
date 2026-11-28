"""
-*- coding: utf-8 -*-
@File  : warehouse_sync.py
@Author: 61ackPink
@Time  : 2026/11/28
@Desc  : 比对 ERP 仓库清单和已登记仓库
"""

from collections import Counter

from django.utils import timezone

from apps.audit.models import OperationLog
from apps.audit.services import create_operation_log
from apps.inventory.erp.errors import ERPConnectionError
from apps.inventory.erp.registry import get_adapter
from apps.inventory.models import InventoryConnection, InventoryStockSource


PREVIEW_STATUSES = (
    "new", "missing", "site_changed", "site_unbound", "code_mismatch", "unchanged",
)


def preview_warehouse_sync(connection, *, operator, audit_context):
    log = {
        "operator": operator,
        "module": "inventory",
        "action": "inventory_connections.warehouse_sync_preview",
        "action_name": "预览仓库同步差异",
        "target_type": "inventory_connection",
        "target_id": connection.pk,
        "target_name": connection.name,
        "audit_context": audit_context,
    }
    try:
        if not connection.is_active or not connection.provider.is_active:
            raise ERPConnectionError("erp_connection_disabled", "服务商或连接已停用。", status_code=409)
        adapter = get_adapter(connection)
        external_warehouses = adapter.list_warehouses()
        _check_connection_after_read(connection, adapter.account_fingerprint)
        rows = _compare_warehouses(connection.pk, external_warehouses)
    except ERPConnectionError as exc:
        create_operation_log(
            **log, result=OperationLog.Result.FAILED, failure_code=exc.code, failure_message=str(exc),
        )
        raise

    counts = Counter(row["status"] for row in rows)
    summary = {status: counts[status] for status in PREVIEW_STATUSES}
    create_operation_log(**log, changes={"erp_warehouse_count": len(external_warehouses), "preview_counts": summary})
    return {
        "connection_id": connection.pk,
        "provider_id": connection.provider_id,
        "previewed_at": timezone.now(),
        "summary": summary,
        "warehouses": rows,
    }


def _check_connection_after_read(original, account_fingerprint):
    # 等 ERP 时不锁本地记录。返回后检查连接有没有被换掉，免得展示另一个账号的仓库。
    current = InventoryConnection.objects.select_related("provider").filter(pk=original.pk).first()
    if (
        current is None
        or not current.is_active
        or not current.provider.is_active
        or current.adapter != original.adapter
        or current.credential_profile != original.credential_profile
        or get_adapter(current).account_fingerprint != account_fingerprint
    ):
        raise ERPConnectionError(
            "inventory_warehouse_preview_connection_changed",
            "读取仓库时连接配置已变化，请重新预览。", status_code=409,
        )


def _compare_warehouses(connection_id, external_warehouses):
    sources = InventoryStockSource.objects.filter(connection_id=connection_id).select_related("site")
    local = {}
    for source in sources:
        key = source.warehouse_code.casefold()
        if key in local:
            raise ERPConnectionError(
                "inventory_warehouse_preview_local_conflict",
                "本地有重复的仓库编码，请先核对仓库设置。", status_code=409,
            )
        local[key] = source

    rows = []
    for warehouse in external_warehouses:
        source = local.pop(warehouse.warehouse_code.casefold(), None)
        rows.append(_preview_row(source, warehouse))
    rows.extend(_preview_row(source, None) for source in local.values())
    return sorted(rows, key=lambda row: (row["group_site_code"] or "", row["warehouse_code"]))


def _preview_row(source, warehouse):
    site = source.site if source else None
    old_site_code = (source.external_site_code or None) if source else None
    erp_site_code = warehouse.site_code if warehouse else None
    if source is None:
        status = "new"
    elif warehouse is None:
        status = "missing"
    elif source.warehouse_code != warehouse.warehouse_code:
        # 数据库可能不区分大小写，实际刷新时 ERP 仓库编码仍按原样核对。
        status = "code_mismatch"
    elif old_site_code and old_site_code != erp_site_code:
        status = "site_changed"
    elif site is None or not old_site_code:
        status = "site_unbound"
    else:
        status = "unchanged"
    return {
        "status": status,
        "warehouse_code": warehouse.warehouse_code if warehouse else source.warehouse_code,
        "warehouse_name": warehouse.name if warehouse else None,
        "source_id": source.pk if source else None,
        "current_warehouse_code": source.warehouse_code if source else None,
        "group_site_code": erp_site_code or old_site_code,
        "erp_site_code": erp_site_code,
        "current_external_site_code": old_site_code,
        "current_site_id": site.pk if site else None,
        "current_site_name": site.name if site else None,
    }
