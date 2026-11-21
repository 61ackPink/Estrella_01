"""
-*- coding: utf-8 -*-
@File  : product_sensitive_service.py
@Author: 61ackPink
@Time  : 2026/11/21
@Desc  : 商品敏感资料修改和脱敏日志服务
"""

from django.db import transaction

from apps.audit.services import create_operation_log
from apps.products.exceptions import ProductManageError
from apps.products.models import Product, ProductSensitiveInfo


_SENSITIVE_FIELDS = (
    "purchase_cost",
    "purchase_currency",
    "reference_price",
    "reference_currency",
    "purchase_url",
    "contact_phone",
    "purchase_notes",
)
_TEXT_FIELDS = {
    "purchase_url",
    "contact_phone",
    "purchase_notes",
}
_CURRENCY_FIELDS = {
    "purchase_currency",
    "reference_currency",
}


@transaction.atomic
def update_product_sensitive_info(
    *,
    product_id,
    operator,
    audit_context=None,
    **data,
):
    """创建或局部修改敏感资料，日志只记录变化字段名称。"""
    product = _get_locked_product(product_id)
    sensitive_info = _get_locked_sensitive_info(product)
    changed_fields = []

    for field in _SENSITIVE_FIELDS:
        if field not in data:
            continue

        value = _normalize_sensitive_value(field, data[field])
        if getattr(sensitive_info, field) == value:
            continue

        setattr(sensitive_info, field, value)
        changed_fields.append(field)

    if not changed_fields:
        raise ProductManageError(
            "商品敏感资料没有变化。",
            code="product_sensitive_not_changed",
        )

    sensitive_info.full_clean()
    if sensitive_info.pk:
        sensitive_info.save(
            update_fields=[*changed_fields, "updated_at"],
        )
    else:
        sensitive_info.save()

    product.updated_by = operator
    product.save(update_fields=["updated_by", "updated_at"])

    # 敏感值不能进入操作日志，只保存发生变化的稳定字段编码。
    create_operation_log(
        operator=operator,
        module="products",
        action="product_sensitive_info.update",
        action_name="修改商品敏感资料",
        target_type="product",
        target_id=product.pk,
        target_name=product.sku or product.name_zh or f"商品 {product.pk}",
        changes={"changed_sensitive_fields": changed_fields},
        audit_context=audit_context,
    )

    return sensitive_info


def _get_locked_product(product_id):
    """锁定所属商品，串行化同一商品的敏感资料写入。"""
    try:
        return Product.objects.select_for_update().get(pk=product_id)
    except Product.DoesNotExist as exc:
        raise ProductManageError(
            "商品不存在。",
            code="product_not_found",
        ) from exc


def _get_locked_sensitive_info(product):
    """锁定已有敏感资料；尚未创建时返回空模型实例。"""
    try:
        return ProductSensitiveInfo.objects.select_for_update().get(
            product=product,
        )
    except ProductSensitiveInfo.DoesNotExist:
        return ProductSensitiveInfo(product=product)


def _normalize_sensitive_value(field, value):
    """按模型规则统一币种和普通文本。"""
    if field in _CURRENCY_FIELDS:
        return (value or "").strip().upper()

    if field in _TEXT_FIELDS:
        return (value or "").strip()

    return value
