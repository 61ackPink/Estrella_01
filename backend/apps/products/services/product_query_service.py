"""
-*- coding: utf-8 -*-
@File  : product_query_service.py
@Author: 61ackPink
@Time  : 2026/11/21
@Desc  : 商品主档列表和详情查询服务
"""

from django.db.models import Prefetch, Q

from apps.products.models import (
    Product,
    ProductCategoryRelation,
    ProductImage,
    ProductTagRelation,
)


def get_product_queryset(*, filters=None):
    """返回已预取普通展示关系的商品查询集。"""
    filters = filters or {}
    products = Product.objects.select_related(
        "created_by",
        "updated_by",
    ).prefetch_related(
        Prefetch(
            "category_relations",
            queryset=(
                ProductCategoryRelation.objects.select_related("category")
                .order_by("sort_order", "id")
            ),
            to_attr="ordered_category_relations",
        ),
        Prefetch(
            "tag_relations",
            queryset=(
                ProductTagRelation.objects.select_related("tag")
                .order_by("tag__name", "id")
            ),
            to_attr="ordered_tag_relations",
        ),
        Prefetch(
            "image_relations",
            queryset=(
                ProductImage.objects.select_related("image_asset")
                .order_by("sort_order", "id")
            ),
            to_attr="ordered_image_relations",
        ),
    )

    keyword = filters.get("keyword", "")
    if keyword:
        products = products.filter(
            Q(sku__icontains=keyword)
            | Q(name_zh__icontains=keyword)
            | Q(name_en__icontains=keyword)
        )

    sku = filters.get("sku", "")
    if sku:
        products = products.filter(sku__iexact=sku)

    status = filters.get("status")
    if status:
        products = products.filter(status=status)

    category_id = filters.get("category_id")
    if category_id is not None:
        products = products.filter(
            category_relations__category_id=category_id,
        )

    tag_id = filters.get("tag_id")
    if tag_id is not None:
        products = products.filter(
            tag_relations__tag_id=tag_id,
        )

    # 分类和标签同时筛选时会产生多表连接，distinct 防止同一商品重复分页。
    return products.distinct().order_by("-created_at", "-id")
