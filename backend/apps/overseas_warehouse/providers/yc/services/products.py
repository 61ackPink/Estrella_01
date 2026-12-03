"""
-*- coding: utf-8 -*-
@File  : products.py
@Author: 61ackPink
@Time  : 2026/12/01
@Desc  : 从元仓读取商品图片和详情
"""

from urllib.parse import urlsplit

from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.providers.yc.api.endpoints import PRODUCT_DETAIL_PATH, PRODUCT_LIST_PATH
from apps.overseas_warehouse.providers.yc.config.field_mappings import (
    PRODUCT_DETAIL_FALLBACK_NAME_FIELD,
    PRODUCT_DETAIL_FIELDS,
    PRODUCT_LIST_IMAGE_FIELDS,
    PRODUCT_SPEC_FIELDS,
    PRODUCT_WAREHOUSE_SPECS_FIELD,
)


PRODUCT_IMAGE_PAGE_SIZE = 100
PRODUCT_IMAGE_MAX_PAGES = 5


def fetch_product_detail(client, customer_sku):
    """按客户 SKU 查一件商品，只返回详情页需要的资料。"""
    response = client.post_authenticated(PRODUCT_DETAIL_PATH, {"customerSku": customer_sku})
    product = response.get("data")
    # 成功响应也要确认 SKU 一致，避免把其他商品的资料展示在当前库存行里。
    if not isinstance(product, dict) or product.get(PRODUCT_DETAIL_FIELDS["customer_sku"]) != customer_sku:
        raise ConnectionServiceError("yc_invalid_product_detail", "元仓商品详情不完整或与所查商品不符。")
    detail = {field: product.get(source) for field, source in PRODUCT_DETAIL_FIELDS.items()}
    # 字段名从配置取，中文名回退、图片校验和规格转换仍按各自规则处理。
    name = detail["name"] or product.get(PRODUCT_DETAIL_FALLBACK_NAME_FIELD)
    images = detail["images"]
    detail["name"] = name if isinstance(name, str) else None
    detail["images"] = [url for url in images if _is_https_image(url)] if isinstance(images, list) else []
    detail["specifications"] = _map_product_specifications(detail["specifications"])
    return detail


def _map_product_specifications(product_specs):
    """把仓库实测的商品和包裹规格转成固定字段，没测量的值留空。"""
    warehouse_specs = product_specs.get(PRODUCT_WAREHOUSE_SPECS_FIELD) if isinstance(product_specs, dict) else None
    # 未测量时也要返回完整字段，避免页面把外层商品录入值当成仓库实测值。
    if not isinstance(warehouse_specs, dict):
        warehouse_specs = {}
    result = {}
    for field, source in PRODUCT_SPEC_FIELDS.items():
        value = warehouse_specs.get(source)
        if isinstance(value, str) and not value.strip():
            value = None
        result[field] = str(value) if type(value) in (int, float, str) else None
    return result


def fetch_product_images_by_sku(client, skus):
    """用当前元仓账号找商品图片，返回客户 SKU 到图片地址的对应关系。"""
    wanted_skus = set(skus)
    images = {}
    # 元仓商品列表无法传多个 SKU。按页找，找齐就停，最多查五页，免得库存页等太久。
    for page in range(1, PRODUCT_IMAGE_MAX_PAGES + 1):
        if not wanted_skus:
            break
        try:
            response = client.post_authenticated(PRODUCT_LIST_PATH, {"page": page, "prePage": PRODUCT_IMAGE_PAGE_SIZE})
        except ConnectionServiceError:
            # 商品接口失败时，已经找到的图片仍可用。库存服务会把剩余图片留空。
            break
        matched, has_next_page = _read_product_images_on_page(response, page, wanted_skus)
        images.update(matched)
        wanted_skus.difference_update(matched)
        if not has_next_page:
            break
    return images


def _read_product_images_on_page(response, page, wanted_skus):
    """从当前商品页取需要的图片，再根据元仓总数判断还有没有下一页。"""
    data = response.get("data")
    if not isinstance(data, dict):
        return {}, False
    rows = data.get("list")
    total = data.get("total")
    if (
        not isinstance(rows, list) or type(total) is not int or total < 0
        or data.get("page") != page or data.get("prePage") != PRODUCT_IMAGE_PAGE_SIZE
    ):
        # 回错页或分页数据不全时停下来，避免继续用错误的总数找图。
        return {}, False

    images = {}
    for row in rows:
        sku = row.get(PRODUCT_LIST_IMAGE_FIELDS["customer_sku"]) if isinstance(row, dict) else None
        if isinstance(sku, str) and sku in wanted_skus:
            images[sku] = _first_https_image(row.get(PRODUCT_LIST_IMAGE_FIELDS["images"]))
    return images, bool(rows) and page * PRODUCT_IMAGE_PAGE_SIZE < total


def _first_https_image(images):
    """按元仓给的顺序挑第一张可直接展示的 HTTPS 图片。"""
    if not isinstance(images, list):
        return None
    return next((url for url in images if _is_https_image(url)), None)


def _is_https_image(url):
    """图片地址必须能直接用 HTTPS 打开，地址里也不能带登录信息。"""
    if not isinstance(url, str) or not url or any(char.isspace() for char in url):
        return False
    try:
        parts = urlsplit(url)
        return parts.scheme == "https" and bool(parts.hostname) and parts.username is None
    except ValueError:
        return False
