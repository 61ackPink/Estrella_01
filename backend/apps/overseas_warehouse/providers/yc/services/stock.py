"""
-*- coding: utf-8 -*-
@File  : stock.py
@Author: 61ackPink
@Time  : 2026/12/01
@Desc  : 校验并转换元仓实时库存分页
"""

from decimal import Decimal, InvalidOperation

from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.providers.yc.config.field_mappings import STOCK_QUANTITY_FIELDS, STOCK_TEXT_FIELDS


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
    text_fields = {field: row.get(source) for field, source in STOCK_TEXT_FIELDS.items()}
    sku = text_fields["external_sku"]
    name = text_fields["product_name"]
    if (
        (row_site is not None and not isinstance(row_site, str))
        or (site_code and row_site and row_site != site_code)
        or not isinstance(sku, str) or not sku.strip()
        or (name is not None and not isinstance(name, str))
    ):
        raise _invalid_stock_response_error()

    # 同个 SKU 可能有不同货主或品质的明细，这里不把它们加成一行。
    return {
        **text_fields,
        **{field: _format_stock_quantity(row.get(source)) for field, source in STOCK_QUANTITY_FIELDS.items()},
    }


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
