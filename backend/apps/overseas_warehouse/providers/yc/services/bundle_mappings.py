"""
-*- coding: utf-8 -*-
@File  : bundle_mappings.py
@Author: 61ackPink
@Time : 2026/12/2 11:23
@Desc : 把元仓组合关系转成统一数据
"""

from urllib.parse import urlsplit

from django.core.exceptions import ValidationError
from django.core.validators import URLValidator


_validate_image_url = URLValidator(schemes=["https"])


def map_bundle_record(source: dict) -> dict:
    """
    把一条元仓组合记录转成统一数据，同一子件出现多次时累加用量
    Args:
        source: 元仓网页接口返回的一条组合记录。

    Returns:
    {
        "external_id": 来源记录ID,
        "bundle_sku": 组合SKU,
        "name": 组合名称,
        "image_url": 组合图片地址（元仓带了这个字段时才提供）,
        "item_image_urls": 按子件 SKU 保存元仓给的图片地址,
        "required_quantities": 子商品所需数量,
    }

    """
    external_id = str(source.get("id") or "").strip()
    bundle_sku = str(source.get("originSku") or "").strip()
    if not external_id or not bundle_sku:
        raise ValueError("组合记录缺少来源 ID 或组合 SKU")

    items = source.get("mapItemList")
    if items is None:
        items = []
    if not isinstance(items, list):
        raise ValueError("组合子件必须是列表。")

    required_quantities = {}
    item_image_urls = {}
    for item in items:
        sku = str(item.get("customerSku") or "").strip()
        if not sku:
            raise ValueError("组合子件缺少客户 SKU。")

        # 沿用旧项目的规则，没填用量时按 1 件算。
        raw_quantity = item.get("quantity")
        quantity = 1 if raw_quantity in (None, "") else int(raw_quantity)
        if quantity <= 0:
            raise ValueError(f"子件 {sku} 每套用量必须大于 0。")

        required_quantities[sku] = required_quantities.get(sku, 0) + quantity
        # 子件可能重复。先保留第一张有效的图，避免后面重复的空值把图盖掉。
        if "imageUrl" in item and not item_image_urls.get(sku):
            item_image_urls[sku] = _read_image_url(item["imageUrl"])

    return {
        "external_id": external_id,
        "bundle_sku": bundle_sku,
        "name": str(source.get("originSkuName") or "").strip(),
        "required_quantities": required_quantities,
        **({"image_url": _read_image_url(source["imageUrls"])} if "imageUrls" in source else {}),
        **({"item_image_urls": item_image_urls} if item_image_urls else {}),
    }


def _read_image_url(value) -> str | None:
    """只保存可直接展示的 HTTPS 地址。缺图或地址无效时留空。"""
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





