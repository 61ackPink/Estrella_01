"""
-*- coding: utf-8 -*-
@File  : stock.py
@Author: 61ackPink
@Time  : 2026/12/01
@Desc  : 校验并转换元仓实时库存分页
"""

from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

from apps.overseas_warehouse.exceptions import ConnectionServiceError


def normalize_stock_page(response, *, warehouse_code, site_code, page, page_size):
    """核对页码、总数和当前仓，再返回统一的库存分页。"""
    data = response.get("data")
    if not isinstance(data, dict):
        raise _invalid_stock_response_error()
    count = data.get("total")
    rows = data.get("list")
    if (
        type(count) is not int or count < 0
        or type(data.get("page")) is not int or data["page"] != page
        or type(data.get("prePage")) is not int or data["prePage"] != page_size
        or not isinstance(rows, list)
        or len(rows) != min(page_size, max(0, count - (page - 1) * page_size))
    ):
        raise _invalid_stock_response_error()

    return {
        "count": count, "page": page, "page_size": page_size,
        "total_pages": max(1, (count + page_size - 1) // page_size),
        "results": [_normalize_stock_row(row, warehouse_code, site_code) for row in rows],
    }


def _normalize_stock_row(row, warehouse_code, site_code):
    """确认来源后取需要的商品与数量字段，保留元仓返回的每条明细。"""
    if not isinstance(row, dict) or row.get("warehouseCode") != warehouse_code:
        raise _invalid_stock_response_error()
    row_site = row.get("siteCode")
    sku = row.get("customerSku")
    name = row.get("customerSkuName")
    if (
        (row_site is not None and not isinstance(row_site, str))
        or (site_code and row_site and row_site != site_code)
        or not isinstance(sku, str) or not sku.strip()
        or (name is not None and not isinstance(name, str))
    ):
        raise _invalid_stock_response_error()

    # 同个 SKU 可能有不同货主或品质的明细，这里不把它们加成一行。
    return {
        "external_sku": sku,
        "product_name": name,
        "total_quantity": _format_stock_quantity(row.get("inventory")),
        "available_quantity": _format_stock_quantity(row.get("available")),
        # prepare 是头程在途，transfer 是调拨在途，待上架由 waitShelf 单独返回。
        "in_transit_quantity": _format_stock_quantity(row.get("prepare")),
        "waiting_for_shelf_quantity": _format_stock_quantity(row.get("waitShelf")),
    }


def normalize_stock_image_page(response, *, page, page_size, wanted_skus):
    """从商品列表的一页挑出所需 SKU 的第一张可展示图片。"""
    data = response.get("data")
    if not isinstance(data, dict):
        return {}, False
    rows = data.get("list")
    total = data.get("total")
    if (
        not isinstance(rows, list) or type(total) is not int or total < 0
        or data.get("page") != page or data.get("prePage") != page_size
    ):
        return {}, False

    images = {}
    for row in rows:
        sku = row.get("customerSku") if isinstance(row, dict) else None
        if isinstance(sku, str) and sku in wanted_skus:
            images[sku] = _first_https_image(row.get("productImages"))
    return images, bool(rows) and page * page_size < total


def _first_https_image(images):
    """取元仓按顺序给的第一张 HTTPS 图片，空值或无法直用的链接让页面显示占位图。"""
    if not isinstance(images, list):
        return None
    for url in images:
        if not isinstance(url, str) or not url or any(char.isspace() for char in url):
            continue
        try:
            parts = urlsplit(url)
            if parts.scheme == "https" and parts.hostname and parts.username is None:
                return url
        except ValueError:
            continue
    return None


def _format_stock_quantity(value):
    """保持数量精度，元仓没给值时保留空值。"""
    if value is None:
        return None
    if type(value) not in (int, Decimal, str):
        raise _invalid_stock_response_error()
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        raise _invalid_stock_response_error() from None
    # 限制文本长度和指数，避免异常数量展开成很大的响应。
    if not number.is_finite() or abs(number.adjusted()) > 30 or len(number.as_tuple().digits) > 40:
        raise _invalid_stock_response_error()
    return format(number, "f")


def _invalid_stock_response_error():
    """返回可读的库存响应错误，不暴露上游原始数据。"""
    return ConnectionServiceError("yc_invalid_stock_response", "元仓库存数据不完整或与所选仓库不符。")
