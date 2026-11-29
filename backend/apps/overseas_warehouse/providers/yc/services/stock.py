"""
-*- coding: utf-8 -*-
@File  : stock.py
@Author: 61ackPink
@Time  : 2026/11/29
@Desc  : 校对元仓库存并转成统一库存字段
"""

import json
from dataclasses import replace
from decimal import Decimal, InvalidOperation
from hashlib import sha256

from apps.overseas_warehouse.providers.contracts.errors import ERPConnectionError
from apps.overseas_warehouse.providers.contracts.stock import StockPage, StockRecord

from ..api.client import invalid_response
from ..api.endpoints import request_stock
from ..config import MAX_STOCK_PAGE_SIZE, MAX_WAREHOUSE_PAGES, warehouse_query_enabled, warehouse_refresh_enabled
from .products import first_image_url, get_stock_images


def read_warehouse_stock(client, *, warehouse_code: str) -> tuple[StockRecord, ...]:
    """查完整仓库。元仓测试环境核对通过后，再在部署配置中开启。"""
    if not warehouse_refresh_enabled():
        raise ERPConnectionError(
            "erp_warehouse_refresh_unverified",
            "请先确认元仓支持省略 SKU 的整仓查询，再开启仓库刷新。",
            status_code=503,
        )
    records = []
    seen_pages = set()
    total = None
    page_size = MAX_STOCK_PAGE_SIZE
    for page in range(1, MAX_WAREHOUSE_PAGES + 1):
        data = _stock_data(client, warehouse_code=warehouse_code, page=page, page_size=page_size)
        items = data["list"]
        returned_total = data.get("total")
        if (
            type(returned_total) is not int or returned_total < 0
            or type(data.get("page")) is not int or data["page"] != page
            or type(data.get("prePage")) is not int or data["prePage"] != page_size
            or (total is not None and total != returned_total)
            or len(items) != min(page_size, max(0, returned_total - len(records)))
        ):
            raise _incomplete_stock()
        total = returned_total
        if total > MAX_WAREHOUSE_PAGES * page_size:
            raise ERPConnectionError("erp_stock_limit_exceeded", "仓库数据超过单次刷新上限。")

        if items:
            # 看原始整页是否重复，单条 SKU 重复仍按原样保留。
            page_key = sha256(json.dumps(items, sort_keys=True, default=str).encode()).digest()
            if page_key in seen_pages:
                raise _incomplete_stock()
            seen_pages.add(page_key)
        records.extend(_stock_record(item, warehouse_code) for item in items)
        if len(records) == total:
            return tuple(records)
    raise _incomplete_stock()


def get_stock(client, *, warehouse_code, external_sku=None, page=1, page_size=20, include_images=True):
    """查选中仓库的一页实时库存，核对仓库、SKU 和分页后再补主图。"""
    # 只有不带 SKU 的仓库列表才需要检查实时查询开关。
    if external_sku is None and not warehouse_query_enabled():
        raise ERPConnectionError(
            "erp_warehouse_refresh_unverified", "请先启用元仓整仓查询。", status_code=503,
        )
    data = _stock_data(
        client, warehouse_code=warehouse_code, page=page, page_size=page_size,
        external_sku=external_sku,
    )
    count = data.get("total")
    if (
        type(count) is not int or count < 0
        or type(data.get("page")) is not int or data["page"] != page
        or type(data.get("prePage")) is not int or data["prePage"] != page_size
        or len(data["list"]) != min(page_size, max(0, count - (page - 1) * page_size))
    ):
        raise _incomplete_stock()
    items = tuple(_stock_record(item, warehouse_code, external_sku) for item in data["list"])
    if include_images:
        missing_skus = {row.external_sku for row in items if row.image_url is None}
        if missing_skus:
            images = get_stock_images(client, missing_skus)
            items = tuple(
                replace(row, image_url=images[row.external_sku])
                if row.image_url is None and row.external_sku in images else row for row in items
            )
    return StockPage(items=items, count=count)


def _incomplete_stock():
    return ERPConnectionError("erp_stock_incomplete", "元仓返回的分页数据不完整，请重新刷新。")


def _stock_data(client, *, warehouse_code, page, page_size, external_sku=None):
    response = request_stock(
        client, warehouse_code=warehouse_code, page=page, page_size=page_size, external_sku=external_sku,
    )
    if response.get("state") in ("000401", "000403"):
        raise ERPConnectionError("erp_stock_access_denied", "元仓拒绝读取库存，请检查账号权限。")
    if response.get("state") == "000429":
        raise ERPConnectionError("erp_stock_rate_limited", "元仓请求过于频繁，请稍后再试。", status_code=429)
    if response.get("state") != "000001":
        raise ERPConnectionError("erp_stock_query_failed", "元仓库存查询失败。")

    data = response.get("data")
    items = data.get("list") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise invalid_response()
    return data


def _stock_record(item, warehouse_code, expected_sku=None):
    if not isinstance(item, dict):
        raise invalid_response()
    sku = item.get("customerSku")
    site_code = item.get("siteCode")
    # 不论是否按 SKU 查询，都要确认这一行确实来自当前仓库。
    if (
        not isinstance(sku, str) or not sku.strip()
        or item.get("warehouseCode") != warehouse_code
        or (expected_sku is not None and sku != expected_sku)
        or (site_code is not None and not isinstance(site_code, str))
    ):
        raise invalid_response()
    return StockRecord(
        warehouse_code=warehouse_code,
        site_code=site_code,
        external_sku=sku,
        total=_quantity(item.get("inventory")),
        available=_quantity(item.get("available")),
        waiting_for_shelf=_quantity(item.get("waitShelf")),
        # 备货和调拨的实际含义要跟元仓确认，先分开留着。
        preparing=_quantity(item.get("prepare")),
        transferring=_quantity(item.get("transfer")),
        product_name=item["customerSkuName"] if isinstance(item.get("customerSkuName"), str) else None,
        image_url=first_image_url(item.get("productImages")),
    )


def _quantity(value):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (str, int, Decimal)):
        raise invalid_response()
    try:
        quantity = Decimal(value)
    except InvalidOperation:
        raise invalid_response() from None
    if not quantity.is_finite():
        raise invalid_response()
    return quantity
