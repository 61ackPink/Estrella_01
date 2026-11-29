"""
-*- coding: utf-8 -*-
@File  : products.py
@Author: 61ackPink
@Time  : 2026/11/28
@Desc  : 读取元仓商品资料并转换为库存详情字段
"""

from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

from apps.overseas_warehouse.providers.contracts.errors import ERPConnectionError
from apps.overseas_warehouse.providers.contracts.product import ProductDetail, ProductSpecifications

from ..api.client import invalid_response
from ..api.endpoints import request_product_detail, request_product_list


def get_stock_images(client, skus):
    """补当前页的主图。元仓不能按多个 SKU 查商品，只取一页目录。"""
    sku = next(iter(skus)) if len(skus) == 1 else None
    try:
        response = request_product_list(client, sku=sku)
    except ERPConnectionError:
        # 图没拿到可以先显示占位图，已经查到的库存照常返回。
        return {}

    data = response.get("data")
    rows = data.get("list") if isinstance(data, dict) else None
    if response.get("state") != "000001" or not isinstance(rows, list):
        return {}

    images = {}
    for row in rows:
        sku = row.get("customerSku") if isinstance(row, dict) else None
        if isinstance(sku, str) and sku in skus and sku not in images:
            image = first_image_url(row.get("productImages"))
            if image is not None:
                images[sku] = image
    return images


def first_image_url(values):
    return next(iter(_image_urls(values)), None)


def get_product_detail(client, sku) -> ProductDetail:
    response = request_product_detail(client, sku)
    state = response.get("state")
    if state == "013002":
        raise ERPConnectionError("erp_product_not_found", "ERP 商品不存在。", status_code=404)
    if state in ("000401", "000403"):
        raise ERPConnectionError("erp_product_access_denied", "ERP 拒绝读取商品资料，请检查账号权限。")
    if state == "000429":
        raise ERPConnectionError("erp_product_rate_limited", "ERP 商品查询过于频繁，请稍后再试。", status_code=429)
    if state != "000001":
        raise ERPConnectionError("erp_product_query_failed", "ERP 商品详情查询失败。")
    item = response.get("data")
    if not isinstance(item, dict) or item.get("customerSku") != sku:
        raise invalid_response()

    specs = item.get("productSpecs")
    specs = specs if isinstance(specs, dict) else {}
    return ProductDetail(
        external_sku=sku,
        name=_text(item.get("productCnName")) or _text(item.get("productName")),
        english_name=_text(item.get("productName")),
        model=_text(item.get("productModel")),
        unit=_text(item.get("unit")),
        images=tuple(_image_urls(item.get("productImages"))),
        specifications=ProductSpecifications(
            length=_decimal_text(specs.get("length")),
            width=_decimal_text(specs.get("width")),
            height=_decimal_text(specs.get("height")),
            weight=_decimal_text(specs.get("weigh")),
            package_length=_decimal_text(specs.get("packageLength")),
            package_width=_decimal_text(specs.get("packageWidth")),
            package_height=_decimal_text(specs.get("packageHeight")),
            package_weight=_decimal_text(specs.get("packageWeigh")),
        ),
    )


def _text(value):
    return value.strip() or None if isinstance(value, str) else None


def _decimal_text(value):
    if isinstance(value, bool) or not isinstance(value, (Decimal, int, str)):
        return None
    try:
        number = Decimal(value)
    except InvalidOperation:
        return None
    return str(number) if number.is_finite() else None


def _image_urls(values):
    if not isinstance(values, list):
        return []
    images = []
    for value in values:
        if not isinstance(value, str) or not value.isprintable():
            continue
        try:
            url = urlsplit(value)
            # 只传普通 HTTPS 图片链接，带账号信息或查询参数的链接留在 ERP。
            if url.scheme == "https" and url.hostname and not (
                url.username or url.password or url.query or url.fragment
            ):
                images.append(value)
        except ValueError:
            continue
    return list(dict.fromkeys(images))
