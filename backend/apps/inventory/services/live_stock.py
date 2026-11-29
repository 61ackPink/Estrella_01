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
from apps.inventory.services.stock_query import visible_stock_sources
from apps.inventory.services.stock_scope import stock_scope_fingerprint


def read_live_stock(source, **filters):
    adapter = get_adapter(source.connection)
    return _read_stock(source, adapter, **filters)


def read_live_product(source, *, external_sku):
    adapter = get_adapter(source.connection)
    product = adapter.get_product_detail(external_sku=external_sku)
    details_fetched_at = timezone.localtime().isoformat()
    # 商品详情已经取过图片，这里只需要查询该仓的库存。
    stock = _read_stock(source, adapter, external_sku=external_sku, page_size=100, include_images=False)
    return {"product": product, "product_fetched_at": details_fetched_at, "stock": stock}


def _read_stock(source, adapter, *, external_sku=None, page=1, page_size=20, include_images=True):
    scope = stock_scope_fingerprint(source, adapter.account_fingerprint)
    stock = adapter.get_stock(
        warehouse_code=source.warehouse_code, external_sku=external_sku, page=page, page_size=page_size,
        include_images=include_images,
    )
    if source.external_site_code and any(item.site_code != source.external_site_code for item in stock.items):
        raise ERPConnectionError("erp_invalid_response", "ERP 库存站点与当前仓库配置不符。")
    fetched_at = timezone.localtime().isoformat()
    # 查 ERP 时可能有人停用了仓库或换了账号。回给页面前再确认一次。
    _check_current_scope(source.pk, scope)

    total_pages = max(1, (stock.count + page_size - 1) // page_size)
    if page > total_pages:
        raise NotFound("页码超出库存范围。")
    return {
        "source_id": source.pk,
        "warehouse_code": source.warehouse_code,
        # 旧页面还在读取这三个字段，实时查询成功时它们现在都是固定值。
        "data_source": "live",
        "failure_code": None,
        "snapshot_id": None,
        "fetched_at": fetched_at,
        "count": stock.count,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
        "results": [_stock_row(item) for item in stock.items],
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


def _stock_row(item):
    return {
        "external_sku": item.external_sku,
        "product_name": item.product_name,
        "image_url": item.image_url,
        "external_site_code": item.site_code or None,
        **{
            field: _quantity_text(getattr(item, field))
            for field in ("total", "available", "waiting_for_shelf", "preparing", "transferring")
        },
    }


def _quantity_text(value):
    return str(value) if value is not None else None
