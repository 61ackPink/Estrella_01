"""
-*- coding: utf-8 -*-
@File  : product_update_service.py
@Author: 61ackPink
@Time  : 2026/11/21
@Desc  : 商品普通字段和分类标签修改服务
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
from apps.products.services.product_status_service import (
    validate_product_active_requirements,
)
from common.database import is_unique_constraint_violation


_RELATION_NOT_SUBMITTED = object()
_PRODUCT_FIELDS = (
    "sku",
    "name_zh",
    "name_en",
    "description_zh",
    "description_en",
    "length_cm",
    "width_cm",
    "height_cm",
    "weight_g",
)
_TEXT_FIELDS = {
    "name_zh",
    "name_en",
    "description_zh",
    "description_en",
}


@transaction.atomic
def update_product(
    *,
    product_id,
    operator,
    audit_context=None,
    **data,
):
    """修改商品普通字段、分类和标签，正常商品保持资料完整。"""
    product = _get_locked_product(product_id)

    category_ids = data.pop("category_ids", _RELATION_NOT_SUBMITTED)
    tag_ids = data.pop("tag_ids", _RELATION_NOT_SUBMITTED)
    old_category_relations = list(
        ProductCategoryRelation.objects.select_for_update()
        .select_related("category")
        .filter(product=product)
        .order_by("sort_order", "id")
    )
    old_tag_relations = list(
        ProductTagRelation.objects.select_for_update()
        .select_related("tag")
        .filter(product=product)
        .order_by("tag__name", "id")
    )

    categories = (
        get_locked_product_categories(category_ids)
        if category_ids is not _RELATION_NOT_SUBMITTED
        else None
    )
    tags = (
        get_locked_product_tags(tag_ids)
        if tag_ids is not _RELATION_NOT_SUBMITTED
        else None
    )
    category_changed = (
        categories is not None
        and [relation.category_id for relation in old_category_relations]
        != [category.pk for category in categories]
    )
    tag_changed = (
        tags is not None
        and {relation.tag_id for relation in old_tag_relations}
        != {tag.pk for tag in tags}
    )

    old_product_snapshot = _build_product_snapshot(product)
    changed_fields = []

    for field in _PRODUCT_FIELDS:
        if field not in data:
            continue

        value = _normalize_product_value(field, data[field])
        if getattr(product, field) == value:
            continue

        setattr(product, field, value)
        changed_fields.append(field)

    if not changed_fields and not category_changed and not tag_changed:
        raise ProductManageError(
            "商品信息没有变化。",
            code="product_not_changed",
        )

    _validate_product_sku(product)
    product.full_clean(exclude={"sku"})
    product.updated_by = operator
    _save_product(
        product,
        update_fields=[*changed_fields, "updated_by", "updated_at"],
    )

    if category_changed:
        ProductCategoryRelation.objects.filter(product=product).delete()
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

    if tag_changed:
        ProductTagRelation.objects.filter(product=product).delete()
        ProductTagRelation.objects.bulk_create(
            [
                ProductTagRelation(product=product, tag=tag)
                for tag in tags
            ]
        )

    if product.status == Product.Status.ACTIVE:
        validate_product_active_requirements(product)

    new_product_snapshot = _build_product_snapshot(product)
    changes = {
        field: {
            "before": old_product_snapshot[field],
            "after": new_product_snapshot[field],
        }
        for field in changed_fields
    }
    if category_changed:
        changes["categories"] = {
            "before": _build_category_snapshot(old_category_relations),
            "after": [
                {
                    "id": category.pk,
                    "name": category.name,
                    "sort_order": sort_order,
                }
                for sort_order, category in enumerate(categories)
            ],
        }
    if tag_changed:
        changes["tags"] = {
            "before": _build_tag_snapshot(old_tag_relations),
            "after": _build_tag_snapshot_from_tags(tags),
        }

    create_operation_log(
        operator=operator,
        module="products",
        action="products.update",
        action_name="修改商品",
        target_type="product",
        target_id=product.pk,
        target_name=product.sku or product.name_zh or f"商品 {product.pk}",
        changes=changes,
        audit_context=audit_context,
    )

    return get_product_queryset().get(pk=product.pk)


def _get_locked_product(product_id):
    """锁定并返回需要修改的商品。"""
    try:
        return Product.objects.select_for_update().get(pk=product_id)
    except Product.DoesNotExist as exc:
        raise ProductManageError(
            "商品不存在。",
            code="product_not_found",
        ) from exc


def _normalize_product_value(field, value):
    """按模型保存规则统一待比较的普通字段。"""
    if field == "sku":
        return (value or "").strip() or None

    if field in _TEXT_FIELDS:
        return (value or "").strip()

    return value


def _validate_product_sku(product):
    """检查 SKU 长度和不区分大小写唯一性。"""
    if product.sku and len(product.sku) > 100:
        raise ProductManageError(
            "SKU 不能超过 100 个字符。",
            code="product_sku_invalid",
        )

    if product.sku and Product.objects.exclude(pk=product.pk).filter(
        sku__iexact=product.sku,
    ).exists():
        raise ProductManageError(
            "这个 SKU 已经被使用。",
            code="product_sku_conflict",
        )


def _save_product(product, **save_kwargs):
    """保存商品，并只转换已确认的并发 SKU 冲突。"""
    try:
        with transaction.atomic():
            product.save(**save_kwargs)
    except IntegrityError as exc:
        if not is_unique_constraint_violation(exc):
            raise

        if product.sku and Product.objects.exclude(pk=product.pk).filter(
            sku__iexact=product.sku,
        ).exists():
            raise ProductManageError(
                "这个 SKU 已经被使用。",
                code="product_sku_conflict",
            ) from exc

        raise


def _build_product_snapshot(product):
    """整理商品普通字段日志快照。"""
    return {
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
    }


def _build_category_snapshot(relations):
    """按商品内顺序整理分类关系日志快照。"""
    return [
        {
            "id": relation.category_id,
            "name": relation.category.name,
            "sort_order": relation.sort_order,
        }
        for relation in relations
    ]


def _build_tag_snapshot(relations):
    """按稳定名称顺序整理标签关系日志快照。"""
    return [
        {"id": relation.tag_id, "name": relation.tag.name}
        for relation in relations
    ]


def _build_tag_snapshot_from_tags(tags):
    """按稳定名称顺序整理目标标签日志快照。"""
    return [
        {"id": tag.pk, "name": tag.name}
        for tag in sorted(
            tags,
            key=lambda item: (item.name, item.pk),
        )
    ]
