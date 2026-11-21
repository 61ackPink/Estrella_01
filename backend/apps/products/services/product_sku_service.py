"""
-*- coding: utf-8 -*-
@File  : product_sku_service.py
@Author: 61ackPink
@Time  : 2026/11/21
@Desc  : 商品 SKU 编号推荐服务
"""

import re

from apps.products.exceptions import ProductManageError
from apps.products.models import Product


SKU_MAX_LENGTH = 100
SKU_MIN_NUMBER_WIDTH = 3


def suggest_product_sku(*, prefix):
    """根据仍存在商品的同前缀数字编号推荐下一个 SKU。"""
    normalized_prefix = prefix.strip()
    sku_pattern = re.compile(
        rf"^{re.escape(normalized_prefix)}-(\d+)$",
        re.IGNORECASE,
    )
    number_width = SKU_MIN_NUMBER_WIDTH
    max_number = 0

    existing_skus = Product.objects.filter(
        sku__istartswith=f"{normalized_prefix}-",
    ).values_list("sku", flat=True)

    for sku in existing_skus.iterator(chunk_size=1000):
        match = sku_pattern.fullmatch(sku or "")
        if match is None:
            continue

        number_text = match.group(1)
        number_width = max(number_width, len(number_text))
        max_number = max(max_number, int(number_text))

    next_number = max_number + 1
    suggested_sku = (
        f"{normalized_prefix}-{next_number:0{number_width}d}"
    )
    if len(suggested_sku) > SKU_MAX_LENGTH:
        raise ProductManageError(
            "这个 SKU 前缀下已经没有可用的推荐编号，请更换前缀或手动填写。",
            code="product_sku_suggestion_exhausted",
        )

    return {
        "prefix": normalized_prefix,
        "suggested_sku": suggested_sku,
    }
