"""
-*- coding: utf-8 -*-
@File  : products.py
@Author: 61ackPink
@Time  : 2026/12/01
@Desc  : 从元仓商品列表读取图片
"""

from urllib.parse import urlsplit

from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.providers.yc.api.endpoints import PRODUCT_LIST_PATH


PRODUCT_IMAGE_PAGE_SIZE = 100
PRODUCT_IMAGE_MAX_PAGES = 5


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
        sku = row.get("customerSku") if isinstance(row, dict) else None
        if isinstance(sku, str) and sku in wanted_skus:
            images[sku] = _first_https_image(row.get("productImages"))
    return images, bool(rows) and page * PRODUCT_IMAGE_PAGE_SIZE < total


def _first_https_image(images):
    """按元仓给的顺序挑第一张可直接展示的 HTTPS 图片。"""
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
