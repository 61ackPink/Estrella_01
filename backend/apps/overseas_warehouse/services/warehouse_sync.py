"""
-*- coding: utf-8 -*-
@File  : warehouse_sync.py
@Author: 61ackPink
@Time  : 2026/11/28
@Desc  : 比对 ERP 仓库清单和已登记仓库
"""

from collections import Counter
import json

from django.core import signing
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.crypto import salted_hmac

from apps.audit.models import OperationLog
from apps.audit.services import create_operation_log
from apps.overseas_warehouse.providers.contracts.errors import ERPConnectionError
from apps.overseas_warehouse.providers.registry import get_adapter
from apps.overseas_warehouse.models import (
    InventoryConnection,
    InventoryProvider,
    InventorySite,
    InventoryStockSource,
)
from common.database.integrity import is_unique_constraint_violation


PREVIEW_STATUSES = (
    "new", "missing", "site_changed", "site_unbound", "code_mismatch", "unchanged", "inactive",
)
PREVIEW_SALT = "inventory.warehouse_sync"
PREVIEW_MAX_AGE = 15 * 60
ALLOWED_ACTIONS = {
    "new": "register", "missing": "disable", "site_changed": "bind_site",
    "site_unbound": "bind_site", "inactive": "enable",
}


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
        external_warehouses, account = _read_warehouse_list(connection)
        current = InventoryConnection.objects.select_related("provider").filter(pk=connection.pk).first()
        _check_connection_after_read(connection, current, account)
        sources = InventoryStockSource.objects.filter(connection=connection).select_related("site")
        rows = _compare_warehouses(sources, external_warehouses)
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
        "preview_token": signing.dumps({
            "connection": connection.pk, "provider": connection.provider_id,
            "operator": operator.pk, "digest": _preview_digest(rows, account),
        }, salt=PREVIEW_SALT),
    }


def _read_warehouse_list(connection):
    if not connection.is_active or not connection.provider.is_active:
        raise ERPConnectionError("erp_connection_disabled", "服务商或连接已停用。", status_code=409)
    adapter = get_adapter(connection.adapter, connection.credential_profile)
    account = adapter.account_fingerprint
    return adapter.list_warehouses(), account


def _check_connection_after_read(original, current, account_fingerprint):
    # 等 ERP 时不锁本地记录。返回后检查连接有没有被换掉，免得展示另一个账号的仓库。
    if (
        current is None
        or not current.is_active
        or not current.provider.is_active
        or current.provider_id != original.provider_id
        or current.adapter != original.adapter
        or current.credential_profile != original.credential_profile
        or get_adapter(current.adapter, current.credential_profile).account_fingerprint != account_fingerprint
    ):
        raise ERPConnectionError(
            "inventory_warehouse_preview_connection_changed",
            "读取仓库时连接配置已变化，请重新预览。", status_code=409,
        )


def _compare_warehouses(sources, external_warehouses):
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
    elif not source.is_active:
        status = "inactive"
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
        "current_is_active": source.is_active if source else None,
    }


def _preview_digest(rows, account):
    content = json.dumps([account, rows], sort_keys=True, ensure_ascii=False)
    return salted_hmac(PREVIEW_SALT, content, algorithm="sha256").hexdigest()


def _stale_preview():
    return ERPConnectionError(
        "inventory_warehouse_sync_stale_preview", "仓库预览已失效，请重新预览再提交。", status_code=409,
    )


def confirm_warehouse_sync(connection, *, preview_token, actions, operator, audit_context):
    try:
        proof = signing.loads(preview_token, salt=PREVIEW_SALT, max_age=PREVIEW_MAX_AGE)
    except signing.BadSignature:
        raise _stale_preview() from None
    if (
        proof.get("connection") != connection.pk
        or proof.get("provider") != connection.provider_id
        or proof.get("operator") != operator.pk
    ):
        raise _stale_preview()

    warehouses, account = _read_warehouse_list(connection)
    try:
        return _apply_warehouse_sync(connection, warehouses, account, proof, actions, operator, audit_context)
    except IntegrityError as exc:
        if not is_unique_constraint_violation(exc):
            raise
        raise _stale_preview() from exc


@transaction.atomic
def _apply_warehouse_sync(original, warehouses, account, proof, actions, operator, audit_context):
    # 和库存刷新一样先锁仓库，再锁连接和站点。同步确认期间只处理本地数据。
    sources = list(InventoryStockSource.objects.select_for_update().filter(
        connection=original,
    ).order_by("pk").prefetch_related("site"))
    current = get_object_or_404(InventoryConnection.objects.select_for_update(), pk=original.pk)
    current.provider = InventoryProvider.objects.select_for_update().get(pk=current.provider_id)
    _check_connection_after_read(original, current, account)

    rows = _compare_warehouses(sources, warehouses)
    if _preview_digest(rows, account) != proof["digest"]:
        raise _stale_preview()
    by_code = {row["warehouse_code"]: row for row in rows}
    sources_by_id = {source.pk: source for source in sources}
    site_ids = {action["site_id"] for action in actions if "site_id" in action}
    sites = InventorySite.objects.select_for_update().filter(
        provider=current.provider, is_active=True, pk__in=site_ids,
    ).order_by("pk").in_bulk()
    if len(sites) != len(site_ids):
        raise ERPConnectionError("inventory_warehouse_sync_invalid_site", "请选择同一服务商的启用站点。", status_code=400)

    applied = []
    for action in actions:
        row = by_code.get(action["warehouse_code"])
        kind = action["action"]
        if (
            not row
            or ALLOWED_ACTIONS.get(row["status"]) != kind
            or (kind == "disable" and not row["current_is_active"])
            or (row["status"] == "site_changed" and row["current_site_id"] == action.get("site_id"))
        ):
            raise ERPConnectionError(
                "inventory_warehouse_sync_invalid_action", "所选仓库、站点或确认操作不符合预览。", status_code=400,
            )
        previous = sources_by_id.get(row["source_id"])
        source = _save_confirmed_warehouse(current, previous, row, action)
        applied.append({"source_id": source.pk, "warehouse_code": source.warehouse_code, "action": kind})
        create_operation_log(
            operator=operator, module="inventory", action="inventory_connections.warehouse_sync_confirm",
            action_name="确认仓库同步", target_type="inventory_stock_source",
            target_id=source.pk, target_name=source.warehouse_code, audit_context=audit_context,
            changes={
                "warehouse_sync_action": kind, "site_id": {"before": row["current_site_id"], "after": source.site_id},
                "external_site_code": {"before": row["current_external_site_code"], "after": source.external_site_code or None},
                "is_active": {"before": row["current_is_active"], "after": source.is_active},
            },
        )
    return {"connection_id": current.pk, "applied": applied}


def _save_confirmed_warehouse(connection, source, row, action):
    kind = action["action"]
    if kind == "register":
        return InventoryStockSource.objects.create(
            connection=connection, warehouse_code=row["warehouse_code"],
            site_id=action["site_id"], external_site_code=row["erp_site_code"],
        )
    if kind == "bind_site":
        source.site_id = action["site_id"]
        source.external_site_code = row["erp_site_code"]
        source.save(update_fields=["site_id", "external_site_code", "updated_at"])
    else:
        source.is_active = kind == "enable"
        source.save(update_fields=["is_active", "updated_at"])
    return source
