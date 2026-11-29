"""
-*- coding: utf-8 -*-
@File  : stock_refresh.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 刷新单仓库存，失败时安全使用同账号的旧快照
"""

from dataclasses import dataclass
from decimal import Decimal, localcontext

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.overseas_warehouse.providers.contracts.errors import ERPConnectionError
from apps.overseas_warehouse.providers.registry import get_adapter
from apps.inventory.models import InventoryStockRecord, InventoryStockSnapshot
from apps.overseas_warehouse.models import (
    InventoryConnection,
    InventoryProvider,
    InventorySite,
    InventoryStockSource,
)
from apps.inventory.services.stock_scope import stock_scope_fingerprint


FALLBACK_CODES = {
    "erp_timeout", "erp_unreachable", "erp_request_failed",
    "erp_stock_rate_limited", "erp_stock_query_failed", "erp_stock_incomplete",
    "erp_stock_limit_exceeded", "erp_invalid_response", "erp_stock_unstorable",
}
QUANTITY_FIELDS = ("total", "available", "waiting_for_shelf", "preparing", "transferring")


@dataclass(frozen=True)
class StockRefreshResult:
    snapshot: InventoryStockSnapshot
    is_stale: bool = False
    failure_code: str | None = None


def refresh_warehouse_stock(source_id: int, *, on_complete=None) -> StockRefreshResult:
    """先读齐所有数据，再一起入库。旧数据回退时要明确标记。"""
    source = InventoryStockSource.objects.select_related("connection__provider", "site").get(pk=source_id)
    _check_source(source, source.connection.provider, source.site)
    adapter = get_adapter(source.connection.adapter, source.connection.credential_profile)
    account = adapter.account_fingerprint
    scope = stock_scope_fingerprint(source, account)

    try:
        records = adapter.read_warehouse_stock(warehouse_code=source.warehouse_code)
        fetched_at = timezone.now()
        rows = [_make_row(source, position, record) for position, record in enumerate(records)]
    except ERPConnectionError as error:
        if error.code not in FALLBACK_CODES:
            raise
        with transaction.atomic():
            current = lock_current_stock_source(source, account)
            snapshot = current.snapshots.select_for_update().filter(account_fingerprint=scope).first()
            if snapshot is None:
                raise
            # 在原快照上留一次回退记录，之后查询也能显示旧数据。原读取时间不变。
            snapshot.last_fallback_at = timezone.now()
            snapshot.last_fallback_code = error.code
            snapshot.save(update_fields=["last_fallback_at", "last_fallback_code"])
            result = StockRefreshResult(snapshot=snapshot, is_stale=True, failure_code=error.code)
            if on_complete is not None:
                on_complete(current, result)
        return result

    # ERP 请求已经结束。锁住来源再次核对，避免刷新期间换账号或停用却写入旧结果。
    with transaction.atomic():
        current = lock_current_stock_source(source, account)
        snapshot = InventoryStockSnapshot.objects.create(
            source=current, fetched_at=fetched_at, account_fingerprint=scope,
        )
        for row in rows:
            row.snapshot = snapshot
        InventoryStockRecord.objects.bulk_create(rows, batch_size=500)
        result = StockRefreshResult(snapshot=snapshot)
        if on_complete is not None:
            on_complete(current, result)
    return result


def _check_source(source, provider, site):
    if not source.is_active or not source.connection.is_active or not provider.is_active or (site and not site.is_active):
        raise ERPConnectionError(
            "erp_stock_source_disabled", "仓库、站点、服务商或连接已停用。", status_code=409,
        )
    if not source.warehouse_code.strip() or (site and site.provider_id != provider.pk):
        raise ERPConnectionError("erp_stock_source_invalid", "库存来源配置不正确。", status_code=409)


def _source_key(source):
    return (
        source.connection_id, source.site_id, source.warehouse_code,
        source.external_site_code, source.updated_at,
        source.connection.adapter, source.connection.credential_profile, source.connection.updated_at,
    )


def lock_current_stock_source(original, account):
    # 分开锁表，站点允许为空，不能把可空连接一起交给数据库锁。
    current = InventoryStockSource.objects.select_for_update().get(pk=original.pk)
    current.connection = InventoryConnection.objects.select_for_update().get(pk=current.connection_id)
    provider = InventoryProvider.objects.select_for_update().get(pk=current.connection.provider_id)
    site = InventorySite.objects.select_for_update().get(pk=current.site_id) if current.site_id else None
    _check_source(current, provider, site)
    if (
        _source_key(current) != _source_key(original)
        or get_adapter(current.connection.adapter, current.connection.credential_profile).account_fingerprint != account
    ):
        raise ERPConnectionError(
            "erp_stock_source_changed", "刷新期间库存来源或账号发生变化，请重新刷新。",
            status_code=409,
        )
    return current


def _make_row(source, position, record):
    if (
        record.warehouse_code != source.warehouse_code
        or (source.external_site_code and record.site_code != source.external_site_code)
        or not isinstance(record.external_sku, str) or not record.external_sku.strip()
    ):
        raise ERPConnectionError("erp_invalid_response", "元仓库存记录的仓库、站点或 SKU 不符合预期。")

    fields = {
        "external_sku": record.external_sku,
        "external_site_code": record.site_code or "",
        **{field: getattr(record, field) for field in QUANTITY_FIELDS},
    }
    try:
        for name in QUANTITY_FIELDS:
            value = fields[name]
            if value is not None:
                if not isinstance(value, Decimal) or not value.is_finite():
                    raise ValidationError("库存数量无效。")
                # 末尾多余的零不影响数值，其他超出表精度的数字整批退回，免得悄悄变小数。
                if not value:
                    fields[name] = Decimal(0)
                elif value.as_tuple().exponent < -8:
                    with localcontext() as context:
                        context.prec = 30
                        fixed_precision = value.quantize(Decimal("0.00000001"))
                    if value != fixed_precision:
                        raise ValidationError("库存数量的小数位数超出范围。")
                    fields[name] = fixed_precision
        return InventoryStockRecord(position=position, **{
            name: InventoryStockRecord._meta.get_field(name).clean(value, None)
            for name, value in fields.items()
        })
    except (ValidationError, ArithmeticError):
        raise ERPConnectionError("erp_stock_unstorable", "库存数量或字段超出保存范围。") from None
