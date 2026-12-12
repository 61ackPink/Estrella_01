"""
-*- coding: utf-8 -*-
@File  : products.py
@Author: 61ackPink
@Time : 2026/12/10 11:56
@Desc : 转换统一商品字段
"""

from urllib.parse import urlsplit

from apps.integrations.warehouse.config import field_config
from apps.integrations.warehouse.yc.common.http import YcRequestsError
from apps.integrations.warehouse.yc.config.field_config import all_field, map_fields


def map_products(rows: list[dict]) -> list[dict]:
    """
    按配置将元仓商品明细转换为系统统一字段
    Args:
        rows:

    Returns:

    """

    product_fields = field_config["product"]
    source_fields = all_field["product"]

    products = []

    for row in rows:
        if not isinstance(row, dict):
            raise YcRequestsError("yc_invalid_response", "元仓商品记录格式不正确。")

        # 1. 按配置取值，并处理缺失字段。
        try:
            product = map_fields(row, fields=product_fields, source_fields=source_fields)
        except ValueError as exc:
            raise YcRequestsError("yc_invalid_response", f"元仓商品记录{exc}") from None

        # 2. SKU 用于匹配库存明细，必须是非空字符串。
        product_sku = product["product_sku"]
        if not isinstance(product_sku, str) or not product_sku.strip():
            raise YcRequestsError("yc_invalid_response", "元仓商品记录缺少有效的 SKU。")

        # 3. 图片列表取第一条有效的 HTTPS 地址，找不到时使用默认值。
        if "image_url" in product:
            images = product["image_url"]
            images = images if isinstance(images, list) else []
            product["image_url"] = product_fields["image_url"]["default"]

            for url in images:
                if not isinstance(url, str) or any(char.isspace() for char in url):
                    continue

                try:
                    parts = urlsplit(url)
                except ValueError:
                    continue

                if parts.scheme == "https" and parts.hostname and parts.username is None:
                    product["image_url"] = url
                    break

        products.append(product)

    return products
