"""
-*- coding: utf-8 -*-
@File  : product_status_service.py
@Author: 61ackPink
@Time  : 2026/11/21
@Desc  : 商品状态流转和正常状态完整性校验服务
"""

from django.db import transaction

from apps.audit.services import create_operation_log
from apps.products.exceptions import ProductManageError
from apps.products.models import (
    Product,
    ProductCategoryRelation,
    ProductImage,
)
from apps.products.services.product_query_service import get_product_queryset


_ALLOWED_STATUS_TRANSITIONS = {
    (Product.Status.DRAFT, Product.Status.ACTIVE),
    (Product.Status.ACTIVE, Product.Status.DISABLED),
    (Product.Status.DISABLED, Product.Status.ACTIVE),
}


@transaction.atomic
def change_product_status(
    *,
    product_id,
    target_status,
    operator,
    audit_context=None,
):
    """按允许的生命周期修改商品状态。"""
    product = _get_locked_product(product_id)
    current_status = product.status

    if current_status == target_status:
        raise ProductManageError(
            "商品已经是目标状态。",
            code="product_status_not_changed",
        )

    if (current_status, target_status) not in _ALLOWED_STATUS_TRANSITIONS:
        raise ProductManageError(
            "不允许执行这个商品状态流转。",
            code="product_status_transition_invalid",
        )

    if target_status == Product.Status.ACTIVE:
        validate_product_active_requirements(product)

    product.status = target_status
    product.updated_by = operator
    product.save(update_fields=["status", "updated_by", "updated_at"])

    create_operation_log(
        operator=operator,
        module="products",
        action="products.change_status",
        action_name="修改商品状态",
        target_type="product",
        target_id=product.pk,
        target_name=product.sku or product.name_zh or f"商品 {product.pk}",
        changes={
            "status": {
                "before": current_status,
                "after": target_status,
            },
        },
        audit_context=audit_context,
    )

    return get_product_queryset().get(pk=product.pk)


def validate_product_active_requirements(product):
    """保证正常商品始终具备已确认的最小完整资料。"""
    missing_fields = []

    if not (product.name_zh or "").strip():
        missing_fields.append("name_zh")

    if not (product.sku or "").strip():
        missing_fields.append("sku")

    if not ProductCategoryRelation.objects.filter(product=product).exists():
        missing_fields.append("categories")

    if not ProductImage.objects.filter(product=product).exists():
        missing_fields.append("images")

    if missing_fields:
        raise ProductManageError(
            "商品资料不完整，不能保持正常状态。",
            code="product_active_requirements_missing",
            details={"missing_fields": missing_fields},
        )

    if Product.objects.exclude(pk=product.pk).filter(
        sku__iexact=product.sku,
    ).exists():
        raise ProductManageError(
            "这个 SKU 已经被使用。",
            code="product_sku_conflict",
        )


def _get_locked_product(product_id):
    """锁定并返回需要修改状态的商品。"""
    try:
        return Product.objects.select_for_update().get(pk=product_id)
    except Product.DoesNotExist as exc:
        raise ProductManageError(
            "商品不存在。",
            code="product_not_found",
        ) from exc
