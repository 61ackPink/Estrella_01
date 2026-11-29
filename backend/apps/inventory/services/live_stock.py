"""
-*- coding: utf-8 -*-
@File  : live_stock.py
@Author: 61ackPink
@Time  : 2026/11/28
@Desc  : 统一实时库存和 ERP 商品详情查询
"""

from django.utils import timezone
from rest_framework.exceptions import NotFound

from apps.inventory.erp.errors import ERPConnectionError
from apps.inventory.erp.registry import get_adapter
from apps.inventory.erp.stock import StockPage
from apps.inventory.services.stock_query import visible_stock_sources
from apps.inventory.services.stock_refresh import FALLBACK_CODES
from apps.inventory.services.stock_scope import stock_scope_fingerprint


def read_live_stock(source, **filters):
    adapter = get_adapter(source.connection)
    return _read_stock(source, adapter, **filters)


def read_live_product(source, *, external_sku):
    adapter = get_adapter(source.connection)
    product = adapter.get_product_detail(external_sku=external_sku)
    details_fetched_at = timezone.localtime().isoformat()
    stock = _read_stock(source, adapter, external_sku=external_sku, page_size=100)
    return {"product": product, "product_fetched_at": details_fetched_at, "stock": stock}


def _read_stock(source, adapter, *, external_sku=None, page=1, page_size=20):
    scope = stock_scope_fingerprint(source, adapter.account_fingerprint)
    snapshot = None
    failure_code = None
    try:
        stock = adapter.get_stock(
            warehouse_code=source.warehouse_code, external_sku=external_sku, page=page, page_size=page_size,
        )
        if source.external_site_code and any(
            item.site_code != source.external_site_code for item in stock.items
        ):
            raise ERPConnectionError("erp_invalid_response", "ERP 库存站点与当前仓库配置不符。")
        fetched_at = timezone.now()
    except ERPConnectionError as error:
        if error.code not in FALLBACK_CODES:
            raise
        _check_current_scope(source.pk, scope)
        snapshot = source.snapshots.filter(account_fingerprint=scope).first()
        if snapshot is None:
            raise
        stock = _snapshot_page(snapshot, external_sku, page, page_size)
        fetched_at = snapshot.fetched_at
        failure_code = error.code
    else:
        _check_current_scope(source.pk, scope)

    total_pages = max(1, (stock.count + page_size - 1) // page_size)
    if page > total_pages:
        raise NotFound("页码超出库存范围。")
    return {
        "source_id": source.pk,
        "warehouse_code": source.warehouse_code,
        "data_source": "fallback" if snapshot else "live",
        "failure_code": failure_code,
        "snapshot_id": snapshot.pk if snapshot else None,
        "fetched_at": timezone.localtime(fetched_at).isoformat(),
        "count": stock.count,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
        "results": [_stock_row(item, from_snapshot=snapshot is not None) for item in stock.items],
    }


def _check_current_scope(source_id, scope):
    current = visible_stock_sources().filter(pk=source_id).first()
    if current is not None:
        account = get_adapter(current.connection).account_fingerprint
        if stock_scope_fingerprint(current, account) == scope:
            return
    raise ERPConnectionError(
        "inventory_live_scope_changed", "查询期间仓库或 ERP 账号范围发生变化，请重新查询。", status_code=409,
    )


def _snapshot_page(snapshot, external_sku, page, page_size):
    records = snapshot.records.all()
    start = (page - 1) * page_size
    stop = start + page_size
    if external_sku is not None:
        # MySQL 可能忽略 SKU 大小写，回退时也要和实时查询的精确匹配一致。
        matched = [record for record in records.filter(external_sku=external_sku) if record.external_sku == external_sku]
        return StockPage(items=tuple(matched[start:stop]), count=len(matched))
    return StockPage(items=tuple(records[start:stop]), count=records.count())


def _stock_row(item, *, from_snapshot):
    return {
        "external_sku": item.external_sku,
        "product_name": None if from_snapshot else item.product_name,
        "external_site_code": (item.external_site_code if from_snapshot else item.site_code) or None,
        **{
            field: _quantity_text(getattr(item, field))
            for field in ("total", "available", "waiting_for_shelf", "preparing", "transferring")
        },
    }


def _quantity_text(value):
    return str(value) if value is not None else None
