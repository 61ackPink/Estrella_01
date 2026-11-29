"""
-*- coding: utf-8 -*-
@File  : product.py
@Author: 61ackPink
@Time  : 2026/11/29
@Desc  : 各 ERP 返回给库存模块的统一商品资料
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ProductSpecifications:
    """规格按 ERP 给出的数字保存，缺值留空。"""

    length: str | None = None
    width: str | None = None
    height: str | None = None
    weight: str | None = None
    package_length: str | None = None
    package_width: str | None = None
    package_height: str | None = None
    package_weight: str | None = None


@dataclass(frozen=True)
class ProductDetail:
    """服务商把原始字段转成这些字段，库存详情可以直接使用。"""

    external_sku: str
    name: str | None = None
    english_name: str | None = None
    model: str | None = None
    unit: str | None = None
    images: tuple[str, ...] = ()
    specifications: ProductSpecifications = field(default_factory=ProductSpecifications)
