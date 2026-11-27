"""
-*- coding: utf-8 -*-
@File  : product_relation_service.py
@Author: 61ackPink
@Time  : 2026/11/21
@Desc  : 商品分类和标签关系选择校验服务
"""

from apps.products.exceptions import ProductManageError
from apps.products.models import ProductCategory, ProductTag
from apps.products.models.category import UNCATEGORIZED_CATEGORY_CODE


def get_locked_product_categories(category_ids):
    """按提交顺序锁定可用于商品的普通启用分类。"""
    if len(category_ids) != len(set(category_ids)):
        raise ProductManageError(
            "商品分类不能重复选择。",
            code="product_category_duplicated",
        )

    if not category_ids:
        try:
            return [
                ProductCategory.objects.select_for_update().get(
                    code=UNCATEGORIZED_CATEGORY_CODE,
                    is_system=True,
                    is_active=True,
                )
            ]
        except ProductCategory.DoesNotExist as exc:
            raise ProductManageError(
                "系统“未分类”不存在或已失效。",
                code="uncategorized_category_unavailable",
            ) from exc

    categories = {
        category.pk: category
        for category in ProductCategory.objects.select_for_update().filter(
            pk__in=category_ids,
            is_active=True,
            is_system=False,
        )
    }
    invalid_ids = [
        category_id
        for category_id in category_ids
        if category_id not in categories
    ]
    if invalid_ids:
        raise ProductManageError(
            "商品分类不存在、已停用或属于系统分类。",
            code="product_category_unavailable",
        )

    return [categories[category_id] for category_id in category_ids]


def get_locked_product_tags(tag_ids):
    """按提交顺序锁定可用于商品的启用标签。"""
    if len(tag_ids) != len(set(tag_ids)):
        raise ProductManageError(
            "商品标签不能重复选择。",
            code="product_tag_duplicated",
        )

    if not tag_ids:
        return []

    tags = {
        tag.pk: tag
        for tag in ProductTag.objects.select_for_update().filter(
            pk__in=tag_ids,
            is_active=True,
        )
    }
    invalid_ids = [tag_id for tag_id in tag_ids if tag_id not in tags]
    if invalid_ids:
        raise ProductManageError(
            "商品标签不存在或已停用。",
            code="product_tag_unavailable",
        )

    return [tags[tag_id] for tag_id in tag_ids]
