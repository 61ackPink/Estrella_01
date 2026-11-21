"""
-*- coding: utf-8 -*-
@File  : product_create_service.py
@Author: 61ackPink
@Time  : 2026/11/21
@Desc  : 商品草稿创建和分类标签关系初始化服务
"""

from django.db import IntegrityError, transaction

from apps.audit.services import create_operation_log
from apps.products.exceptions import ProductManageError
from apps.products.models import (
    Product,
    ProductCategoryRelation,
    ProductTagRelation,
)
from apps.products.services.product_query_service import get_product_queryset
from apps.products.services.product_relation_service import (
    get_locked_product_categories,
    get_locked_product_tags,
)
from common.database import is_unique_constraint_violation


@transaction.atomic
def create_product(
    *,
    operator,
    audit_context=None,
    category_ids=None,
    tag_ids=None,
    sku=None,
    name_zh="",
    name_en="",
    description_zh="",
    description_en="",
    length_cm=None,
    width_cm=None,
    height_cm=None,
    weight_g=None,
):
    """创建草稿商品，并在同一事务中初始化分类、标签和日志。"""
    categories = get_locked_product_categories(category_ids or [])
    tags = get_locked_product_tags(tag_ids or [])
    normalized_sku = (sku or "").strip() or None

    if (
        normalized_sku
        and Product.objects.filter(sku__iexact=normalized_sku).exists()
    ):
        raise ProductManageError(
            "这个 SKU 已经被使用。",
            code="product_sku_conflict",
        )

    if normalized_sku and len(normalized_sku) > 100:
        raise ProductManageError(
            "SKU 不能超过 100 个字符。",
            code="product_sku_invalid",
        )

    product = Product(
        sku=normalized_sku,
        name_zh=name_zh,
        name_en=name_en,
        description_zh=description_zh,
        description_en=description_en,
        length_cm=length_cm,
        width_cm=width_cm,
        height_cm=height_cm,
        weight_g=weight_g,
        status=Product.Status.DRAFT,
        created_by=operator,
        updated_by=operator,
    )
    # SKU 唯一性已由服务预检查和数据库约束共同处理。这里排除 SKU，
    # 避免并发插入先被模型约束转换成不稳定文案，保存时统一转为业务错误。
    product.full_clean(exclude={"sku"})
    _save_product(product)

    ProductCategoryRelation.objects.bulk_create(
        [
            ProductCategoryRelation(
                product=product,
                category=category,
                sort_order=sort_order,
            )
            for sort_order, category in enumerate(categories)
        ]
    )
    ProductTagRelation.objects.bulk_create(
        [
            ProductTagRelation(product=product, tag=tag)
            for tag in tags
        ]
    )

    create_operation_log(
        operator=operator,
        module="products",
        action="products.create",
        action_name="创建商品",
        target_type="product",
        target_id=product.pk,
        target_name=product.sku or product.name_zh or f"商品 {product.pk}",
        changes={
            "product": {
                "after": _build_product_snapshot(product),
            },
            "categories": {
                "after": [
                    {
                        "id": category.pk,
                        "name": category.name,
                        "sort_order": sort_order,
                    }
                    for sort_order, category in enumerate(categories)
                ],
            },
            "tags": {
                "after": [
                    {"id": tag.pk, "name": tag.name}
                    for tag in tags
                ],
            },
        },
        audit_context=audit_context,
    )

    return get_product_queryset().get(pk=product.pk)


def _save_product(product):
    """保存商品，并只转换已确认的并发 SKU 冲突。"""
    try:
        with transaction.atomic():
            product.save()
    except IntegrityError as exc:
        if not is_unique_constraint_violation(exc):
            raise

        if product.sku and Product.objects.filter(
            sku__iexact=product.sku,
        ).exists():
            raise ProductManageError(
                "这个 SKU 已经被使用。",
                code="product_sku_conflict",
            ) from exc

        raise


def _build_product_snapshot(product):
    """整理商品创建日志快照。"""
    return {
        "id": product.pk,
        "sku": product.sku,
        "name_zh": product.name_zh,
        "name_en": product.name_en,
        "description_zh": product.description_zh,
        "description_en": product.description_en,
        "length_cm": (
            str(product.length_cm) if product.length_cm is not None else None
        ),
        "width_cm": (
            str(product.width_cm) if product.width_cm is not None else None
        ),
        "height_cm": (
            str(product.height_cm) if product.height_cm is not None else None
        ),
        "weight_g": (
            str(product.weight_g) if product.weight_g is not None else None
        ),
        "status": product.status,
    }
