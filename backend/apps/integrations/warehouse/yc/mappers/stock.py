"""
-*- coding: utf-8 -*-
@File  : stock.py
@Author: 61ackPink
@Time : 2026/12/8 18:31
@Desc : 将元仓库存明细转换为系统统一字段
"""

from apps.integrations.warehouse.config import field_config
from apps.integrations.warehouse.yc.common.http import YcRequestsError
from apps.integrations.warehouse.yc.config.field_config import all_field, map_fields


def map_stock(rows: list[dict], *, code: str) -> list[dict]:
    """核对明细所属仓库，返回按配置整理好的库存明细列表。"""
    stock_fields = field_config["stock"]
    source_fields = all_field["stock"]
    results = []

    for row in rows:
        # 1. 确认明细属于本次查询的仓库。
        if not isinstance(row, dict) or row.get("warehouseCode") != code:
            raise YcRequestsError(
                "yc_invalid_response",
                "元仓返回的库存明细与请求的仓库不符。",
            )

        # 2. 按配置取值，并处理缺失字段。
        try:
            result = map_fields(row, fields=stock_fields, source_fields=source_fields)
        except ValueError as exc:
            raise YcRequestsError("yc_invalid_response", f"元仓库存明细{exc}") from None

        # 3. 商品 SKU 用于搜索和匹配商品，必须是非空字符串。
        product_sku = result["product_sku"]
        if not isinstance(product_sku, str) or not product_sku.strip():
            raise YcRequestsError(
                "yc_invalid_response",
                "元仓库存明细缺少有效的商品 SKU。",
            )

        results.append(result)

    return results
