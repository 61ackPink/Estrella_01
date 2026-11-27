"""
-*- coding: utf-8 -*-
@File  : product_update_service.py
@Author: 61ackPink
@Time  : 2026/11/21
@Desc  : 商品普通字段、关系和敏感资料修改服务
"""

from django.db import IntegrityError, transaction

from apps.assets.models import ImageAsset
from apps.audit.services import create_operation_log
from apps.products.exceptions import ProductManageError
from apps.products.models import (
    Product,
    ProductCategoryRelation,
    ProductImage,
    ProductSensitiveInfo,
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
_IMAGE_NOT_SUBMITTED = object()
_SENSITIVE_NOT_SUBMITTED = object()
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
_SENSITIVE_FIELDS = (
    "purchase_cost",
    "purchase_currency",
    "reference_price",
    "reference_currency",
    "purchase_url",
    "contact_phone",
    "purchase_notes",
)
_SENSITIVE_TEXT_FIELDS = {
    "purchase_url",
    "contact_phone",
    "purchase_notes",
}
_SENSITIVE_CURRENCY_FIELDS = {
    "purchase_currency",
    "reference_currency",
}


@transaction.atomic
def update_product(
    *,
    product_id,
    operator,
    audit_context=None,
    **data,
):
    """修改商品普通字段、关系和敏感资料，正常商品保持完整。"""
    product = _get_locked_product(product_id)

    category_ids = data.pop("category_ids", _RELATION_NOT_SUBMITTED)
    tag_ids = data.pop("tag_ids", _RELATION_NOT_SUBMITTED)
    image_ids = data.pop("image_ids", _IMAGE_NOT_SUBMITTED)
    sensitive_data = data.pop(
        "sensitive_data",
        _SENSITIVE_NOT_SUBMITTED,
    )
    audit_changes = data.pop("audit_changes", None)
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
    old_image_relations = (
        list(
            ProductImage.objects.select_for_update()
            .select_related("image_asset")
            .filter(product=product)
            .order_by("sort_order", "id")
        )
        if image_ids is not _IMAGE_NOT_SUBMITTED
        else []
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
    image_assets = (
        _get_locked_image_assets(image_ids)
        if image_ids is not _IMAGE_NOT_SUBMITTED
        else None
    )
    sensitive_info = (
        _get_locked_sensitive_info(product)
        if sensitive_data is not _SENSITIVE_NOT_SUBMITTED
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
    image_changed = (
        image_assets is not None
        and [
            relation.image_asset_id
            for relation in old_image_relations
        ]
        != [image_asset.pk for image_asset in image_assets]
    )

    old_product_snapshot = _build_product_snapshot(product)
    changed_fields = []
    changed_sensitive_fields = []

    for field in _PRODUCT_FIELDS:
        if field not in data:
            continue

        value = _normalize_product_value(field, data[field])
        if getattr(product, field) == value:
            continue

        setattr(product, field, value)
        changed_fields.append(field)

    if sensitive_info is not None:
        for field in _SENSITIVE_FIELDS:
            if field not in sensitive_data:
                continue

            value = _normalize_sensitive_value(
                field,
                sensitive_data[field],
            )
            if getattr(sensitive_info, field) == value:
                continue

            setattr(sensitive_info, field, value)
            changed_sensitive_fields.append(field)

    if not any(
        (
            changed_fields,
            category_changed,
            tag_changed,
            image_changed,
            changed_sensitive_fields,
        )
    ):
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

    if image_changed:
        ProductImage.objects.filter(product=product).delete()
        ProductImage.objects.bulk_create(
            [
                ProductImage(
                    product=product,
                    image_asset=image_asset,
                    sort_order=sort_order,
                )
                for sort_order, image_asset in enumerate(image_assets)
            ]
        )

    if changed_sensitive_fields:
        sensitive_info.full_clean()
        if sensitive_info.pk:
            sensitive_info.save(
                update_fields=[
                    *changed_sensitive_fields,
                    "updated_at",
                ],
            )
        else:
            sensitive_info.save()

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
    if image_changed:
        changes["images"] = {
            "before": _build_image_snapshot(old_image_relations),
            "after": [
                {
                    "id": image_asset.pk,
                    "original_filename": image_asset.original_filename,
                    "sort_order": sort_order,
                }
                for sort_order, image_asset in enumerate(image_assets)
            ],
        }
    if changed_sensitive_fields:
        # 敏感值不能进入日志，只保存发生变化的稳定字段编码。
        changes["changed_sensitive_fields"] = changed_sensitive_fields
    if audit_changes:
        changes.update(audit_changes)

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


def _normalize_sensitive_value(field, value):
    """统一敏感资料币种和普通文本，金额保留 Decimal。"""
    if field in _SENSITIVE_CURRENCY_FIELDS:
        return (value or "").strip().upper()

    if field in _SENSITIVE_TEXT_FIELDS:
        return (value or "").strip()

    return value


def _get_locked_image_assets(image_ids):
    """按提交顺序锁定已有且不重复的公共图片资源。"""
    if len(image_ids) != len(set(image_ids)):
        raise ProductManageError(
            "商品图片不能重复选择。",
            code="product_image_duplicated",
        )

    image_assets = {
        image_asset.pk: image_asset
        for image_asset in ImageAsset.objects.select_for_update().filter(
            pk__in=image_ids,
        )
    }
    missing_ids = [
        image_id for image_id in image_ids if image_id not in image_assets
    ]
    if missing_ids:
        raise ProductManageError(
            "图片资源不存在。",
            code="product_image_unavailable",
        )

    return [image_assets[image_id] for image_id in image_ids]


def _get_locked_sensitive_info(product):
    """锁定已有敏感资料；尚未创建时返回空模型实例。"""
    try:
        return ProductSensitiveInfo.objects.select_for_update().get(
            product=product,
        )
    except ProductSensitiveInfo.DoesNotExist:
        return ProductSensitiveInfo(product=product)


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


def _build_image_snapshot(relations):
    """按商品内顺序整理图片关系日志快照。"""
    return [
        {
            "id": relation.image_asset_id,
            "original_filename": relation.image_asset.original_filename,
            "sort_order": relation.sort_order,
        }
        for relation in relations
    ]
