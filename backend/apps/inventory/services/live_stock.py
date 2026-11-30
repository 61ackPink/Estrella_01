"""
-*- coding: utf-8 -*-
@File  : live_stock.py
@Author: 61ackPink
@Time  : 2026/11/28
@Desc  : 统一实时库存和 ERP 商品详情查询
"""

from concurrent.futures import ThreadPoolExecutor

from django.utils import timezone
from rest_framework.exceptions import NotFound

from apps.inventory.services.stock_scope import stock_scope_fingerprint
from apps.overseas_warehouse.providers.contracts.errors import ERPConnectionError
from apps.overseas_warehouse.providers.registry import get_adapter
from apps.overseas_warehouse.services.warehouse_scope import visible_stock_sources


def read_live_stock(source, *, external_sku=None, page=1, page_size=20, include_images=True):
    adapter = get_adapter(source.connection.adapter, source.connection.credential_profile)
    scope = stock_scope_fingerprint(source, adapter.account_fingerprint)
    stock, fetched_at = _fetch_stock(
        adapter, source.warehouse_code, external_sku=external_sku,
        page=page, page_size=page_size, include_images=include_images,
    )
    return _stock_response(source, scope, stock, fetched_at, page=page, page_size=page_size)


def read_live_product(source, *, external_sku):
    connection = source.connection
    product_adapter = get_adapter(connection.adapter, connection.credential_profile)
    stock_adapter = get_adapter(connection.adapter, connection.credential_profile)
    if product_adapter.account_fingerprint != stock_adapter.account_fingerprint:
        raise _scope_changed_error()
    scope = stock_scope_fingerprint(source, product_adapter.account_fingerprint)
    page_size = 100
    # 两项都只向 ERP 读取，分别用自己的客户端。查库存时无需再取商品图。
    with ThreadPoolExecutor(max_workers=1) as executor:
        stock_query = executor.submit(
            _fetch_stock, stock_adapter, source.warehouse_code, external_sku=external_sku,
            page=1, page_size=page_size, include_images=False,
        )
        product = product_adapter.get_product_detail(external_sku=external_sku)
        details_fetched_at = timezone.localtime().isoformat()
        stock, fetched_at = stock_query.result()
    return {
        "product": product,
        "product_fetched_at": details_fetched_at,
        "stock": _stock_response(source, scope, stock, fetched_at, page=1, page_size=page_size),
    }


def _fetch_stock(adapter, warehouse_code, *, external_sku, page, page_size, include_images):
    stock = adapter.get_stock(
        warehouse_code=warehouse_code, external_sku=external_sku, page=page, page_size=page_size,
        include_images=include_images,
    )
    return stock, timezone.now()


def _stock_response(source, scope, stock, fetched_at, *, page, page_size):
    if source.external_site_code and any(item.site_code != source.external_site_code for item in stock.items):
        raise ERPConnectionError("erp_invalid_response", "ERP 库存站点与当前仓库配置不符。")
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
        "fetched_at": timezone.localtime(fetched_at).isoformat(),
        "count": stock.count,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
        "results": stock.items,
    }


def _check_current_scope(source_id, scope):
    current = visible_stock_sources().filter(pk=source_id).first()
    if current is not None:
        account = get_adapter(current.connection.adapter, current.connection.credential_profile).account_fingerprint
        if stock_scope_fingerprint(current, account) == scope:
            return
    raise _scope_changed_error()


def _scope_changed_error():
    return ERPConnectionError(
        "inventory_live_scope_changed", "查询期间仓库或 ERP 账号范围发生变化，请重新查询。", status_code=409,
    )


