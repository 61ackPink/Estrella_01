"""
-*- coding: utf-8 -*-
@File  : bundles.py
@Author: 61ackPink
@Time : 2026/12/12 10:52
@Desc : 转换统一组合字段
"""
from urllib.parse import urlsplit

from django.core.exceptions import ValidationError
from django.core.validators import URLValidator

from apps.integrations.warehouse.config import field_config
from apps.integrations.warehouse.yc.config.field_config import all_field, map_fields
from apps.integrations.warehouse.yc.common.http import YcRequestsError


_validate_image_url = URLValidator(schemes=["https"])


def _read_image_url(value: object) -> str | None:
    """读取可直接展示的 HTTPS 图片地址。"""
    if not isinstance(value, str):
        return None

    url = value.strip()
    try:
        _validate_image_url(url)
        if urlsplit(url).username is not None:
            return None
    except (ValidationError, ValueError):
        return None

    return url


def _map_bundle(row: dict) -> dict:
    """
    按配置将一条元仓组合记录转换成系统统一字段

    Args:
        row: 元仓网页接口返回的一条组合记录。

    Returns:
        转换后的组合资料，以及按商品 SKU 合并的子件清单。
    """

    # 1. 按配置读取组合资料和原始子件列表。
    if not isinstance(row, dict):
        raise YcRequestsError("yc_invalid_response", "元仓组合记录格式不正确。")

    bundle_source_fields = all_field["bundle"]
    item_source_fields = all_field["bundle_item"]
    item_fields = field_config["bundle_item"]

    try:
        bundle = map_fields(row, fields=field_config["bundle"], source_fields=bundle_source_fields)
    except ValueError as exc:
        raise YcRequestsError("yc_invalid_response", f"元仓组合记录{exc}") from None

    bundle_sku = bundle["bundle_sku"]
    if not isinstance(bundle_sku, str) or not bundle_sku.strip():
        raise YcRequestsError("yc_invalid_response", "元仓组合记录缺少有效的组合 SKU。")
    bundle["bundle_sku"] = bundle_sku.strip()

    if not isinstance(bundle["items"], list):
        raise YcRequestsError("yc_invalid_response", "元仓组合子件必须是列表。")

    # 2. 根据子件配置读取字段，校验商品 SKU 和每套用量。
    items_by_sku = {}
    for row_item in bundle["items"]:
        if not isinstance(row_item, dict):
            raise YcRequestsError("yc_invalid_response", "元仓组合子件格式不正确。")

        try:
            item = map_fields(row_item, fields=item_fields, source_fields=item_source_fields)
        except ValueError as exc:
            raise YcRequestsError("yc_invalid_response", f"元仓组合子件{exc}") from None

        product_sku = item["product_sku"]
        if not isinstance(product_sku, str) or not product_sku.strip():
            raise YcRequestsError("yc_invalid_response", "元仓组合子件缺少有效的商品 SKU。")
        product_sku = product_sku.strip()
        item["product_sku"] = product_sku

        quantity = item["required_quantity"]
        if quantity == "":
            quantity = item_fields["required_quantity"]["default"]

        try:
            if type(quantity) not in (int, str):
                raise ValueError
            quantity = int(quantity)
        except ValueError:
            raise YcRequestsError("yc_invalid_response", "元仓组合子件用量必须是整数。") from None

        if quantity <= 0:
            raise YcRequestsError("yc_invalid_response", "元仓组合子件用量必须大于 0。")
        item["required_quantity"] = quantity

        # 3. 校验子件图片。来源没有图片字段时，省略输出字段。
        if item_source_fields["img_url"] in row_item:
            item["img_url"] = _read_image_url(item["img_url"])
        else:
            item.pop("img_url", None)

        # 4. 相同 SKU 累加用量，其他资料保留首条，图片取第一张有效地址。
        saved_item = items_by_sku.get(product_sku)
        if saved_item is None:
            items_by_sku[product_sku] = item
            continue

        saved_item["required_quantity"] += quantity
        if item.get("img_url") and not saved_item.get("img_url"):
            saved_item["img_url"] = item["img_url"]
        elif "img_url" in item and "img_url" not in saved_item:
            saved_item["img_url"] = None

    # 5. 校验组合图片并返回转换结果。
    if bundle_source_fields["img_url"] in row:
        bundle["img_url"] = _read_image_url(bundle["img_url"])
    else:
        bundle.pop("img_url", None)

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