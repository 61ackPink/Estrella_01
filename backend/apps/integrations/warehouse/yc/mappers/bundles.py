"""
-*- coding: utf-8 -*-
@File  : bundles.py
@Author: 61ackPink
@Time : 2026/12/12 10:52
@Desc : 转换统一组合字段
"""

from apps.integrations.warehouse.config import field_config
from apps.integrations.warehouse.yc.common.http import YcRequestsError
from apps.integrations.warehouse.yc.config.field_config import all_field, map_fields


def _map_bundle(row: dict) -> dict:
    """
    按配置转换一条元仓组合记录，并合并重复子件

    Args:
        row: 元仓返回的原始组合记录。

    Returns:
        转换后的组合资料和子件清单。
    """
    try:
        # 1. 转换组合字段，数字来源 ID 统一转成字符串。
        bundle = map_fields(row, fields=field_config["bundle"], source_fields=all_field["bundle"])
        if type(bundle["bundle_id"]) is int:
            bundle["bundle_id"] = str(bundle["bundle_id"])

        if not isinstance(bundle["items"], list):
            raise ValueError("子件清单必须是列表。")

        # 2. 转换子件字段，相同 SKU 累加每套用量。
        item_fields = field_config["bundle_item"]
        items_by_sku = {}
        for source_item in bundle["items"]:
            item = map_fields(source_item, fields=item_fields, source_fields=all_field["bundle_item"])
            sku = item["product_sku"]
            if not isinstance(sku, str) or not sku.strip():
                raise ValueError("子件缺少有效的商品 SKU。")

            quantity = item["required_quantity"]
            if quantity == "":
                quantity = item_fields["required_quantity"]["default"]
            if type(quantity) not in (int, str):
                raise ValueError("子件用量必须是整数。")
            try:
                quantity = int(quantity)
            except ValueError:
                raise ValueError("子件用量必须是整数。") from None
            if quantity <= 0:
                raise ValueError("子件用量必须大于 0。")

            sku = sku.strip()
            if sku in items_by_sku:
                items_by_sku[sku]["required_quantity"] += quantity
            else:
                item["product_sku"] = sku
                item["required_quantity"] = quantity
                items_by_sku[sku] = item

    except ValueError as exc:
        raise YcRequestsError("yc_invalid_response", f"元仓组合记录转换失败：{exc}") from None

    # 3. 返回组合资料和合并后的子件清单。
    bundle["items"] = list(items_by_sku.values())
    return bundle


def map_bundles(rows: list[dict]) -> list[dict]:
    """
    按配置将元仓组合列表转换为系统统一字段

    Args:
        rows: 元仓返回的原始组合记录列表。

    Returns:
        转换后的组合列表，每条组合包含自己的子件清单。
    """
    bundles = []

    for row in rows:
        bundles.append(_map_bundle(row))

    return bundles