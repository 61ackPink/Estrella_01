"""
-*- coding: utf-8 -*-
@File  : __init__.py
@Author: 61ackPink
@Time  : 2026/11/20
@Desc  : 商品模型统一导出
"""

from apps.products.models.attachment import ProductAttachment
from apps.products.models.category import ProductCategory
from apps.products.models.product import Product, ProductSensitiveInfo
from apps.products.models.relations import (
    ProductCategoryRelation,
    ProductImage,
    ProductTagRelation,
)
from apps.products.models.tag import ProductTag


__all__ = [
    "Product",
    "ProductAttachment",
    "ProductCategory",
    "ProductCategoryRelation",
    "ProductImage",
    "ProductSensitiveInfo",
    "ProductTag",
    "ProductTagRelation",
]
