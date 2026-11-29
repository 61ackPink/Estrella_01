"""
-*- coding: utf-8 -*-
@File  : products.py
@Author: 61ackPink
@Time  : 2026/11/28
@Desc  : 读取元仓商品资料并转换为库存详情字段
"""

from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

from apps.inventory.erp.errors import ERPConnectionError

from .client import PRODUCT_DETAIL_PATH, invalid_response


def get_product_detail(client, sku):
    response = client.post(PRODUCT_DETAIL_PATH, {"customerSku": sku}, authorization=client.login())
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
    return {
        "external_sku": sku,
        "name": _text(item.get("productCnName")) or _text(item.get("productName")),
        "english_name": _text(item.get("productName")),
        "model": _text(item.get("productModel")),
        "unit": _text(item.get("unit")),
        "images": _image_urls(item.get("productImages")),
        "specifications": {
            field: _decimal_text(specs.get(raw_key))
            for field, raw_key in (
                ("length", "length"), ("width", "width"), ("height", "height"), ("weight", "weigh"),
                ("package_length", "packageLength"), ("package_width", "packageWidth"),
                ("package_height", "packageHeight"), ("package_weight", "packageWeigh"),
            )
        },
    }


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
