"""
-*- coding: utf-8 -*-
@File  : product_image_service.py
@Author: 61ackPink
@Time  : 2026/11/21
@Desc  : 商品图片关系整体替换和主图排序服务
"""

from django.db import transaction

from apps.assets.models import ImageAsset
from apps.audit.services import create_operation_log
from apps.products.exceptions import ProductManageError
from apps.products.models import Product, ProductImage
from apps.products.services.product_query_service import get_product_queryset
from apps.products.services.product_status_service import (
    validate_product_active_requirements,
)


@transaction.atomic
def replace_product_images(
    *,
    product_id,
    image_ids,
    operator,
    audit_context=None,
):
    """按提交顺序整体替换商品图片，正常商品保持至少一张图片。"""
    if len(image_ids) != len(set(image_ids)):
        raise ProductManageError(
            "商品图片不能重复选择。",
            code="product_image_duplicated",
        )

    product = _get_locked_product(product_id)

    old_relations = list(
        ProductImage.objects.select_for_update()
        .select_related("image_asset")
        .filter(product=product)
        .order_by("sort_order", "id")
    )
    image_assets = _get_locked_image_assets(image_ids)
    old_image_ids = [
        relation.image_asset_id
        for relation in old_relations
    ]

    if old_image_ids == image_ids:
        raise ProductManageError(
            "商品图片没有变化。",
            code="product_images_not_changed",
        )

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

    if product.status == Product.Status.ACTIVE:
        validate_product_active_requirements(product)

    product.updated_by = operator
    product.save(update_fields=["updated_by", "updated_at"])

    create_operation_log(
        operator=operator,
        module="products",
        action="product_images.update",
        action_name="修改商品图片",
        target_type="product",
        target_id=product.pk,
        target_name=product.sku or product.name_zh or f"商品 {product.pk}",
        changes={
            "images": {
                "before": _build_relation_snapshot(old_relations),
                "after": [
                    {
                        "id": image_asset.pk,
                        "original_filename": image_asset.original_filename,
                        "sort_order": sort_order,
                    }
                    for sort_order, image_asset in enumerate(image_assets)
                ],
            },
        },
        audit_context=audit_context,
    )

    return get_product_queryset().get(pk=product.pk)


def _get_locked_product(product_id):
    """锁定并返回需要修改图片的商品。"""
    try:
        return Product.objects.select_for_update().get(pk=product_id)
    except Product.DoesNotExist as exc:
        raise ProductManageError(
            "商品不存在。",
            code="product_not_found",
        ) from exc


def _get_locked_image_assets(image_ids):
    """按提交顺序锁定已经存在的公共图片资源。"""
    image_assets = {
        image_asset.pk: image_asset
        for image_asset in ImageAsset.objects.select_for_update().filter(
            pk__in=image_ids,
        )
    }
    missing_ids = [
        image_id
        for image_id in image_ids
        if image_id not in image_assets
    ]
    if missing_ids:
        raise ProductManageError(
            "图片资源不存在。",
            code="product_image_unavailable",
        )

    return [image_assets[image_id] for image_id in image_ids]


def _build_relation_snapshot(relations):
    """按商品内顺序整理图片关系日志快照。"""
    return [
        {
            "id": relation.image_asset_id,
            "original_filename": relation.image_asset.original_filename,
            "sort_order": relation.sort_order,
        }
        for relation in relations
    ]
