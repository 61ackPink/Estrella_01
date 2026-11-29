"""
-*- coding: utf-8 -*-
@File  : product_mapping.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 处理库存 SKU 与内部商品的人工关联
"""

from hashlib import sha256

from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404

from apps.audit.services import create_operation_log
from apps.overseas_warehouse.providers.registry import get_adapter
from apps.inventory.models import InventoryProductMapping, InventoryStockRecord
from apps.overseas_warehouse.services.warehouse_scope import visible_stock_sources
from apps.inventory.services.stock_refresh import lock_current_stock_source
from apps.inventory.services.stock_scope import stock_scope_fingerprint
from apps.products.models import Product
from common.database.integrity import is_unique_constraint_violation


class ProductMappingError(Exception):
    def __init__(self, code, message, status_code=409):
        super().__init__(message)
        self.code = code
        self.status_code = status_code


def _get_linkable_product(product_id):
    product = get_object_or_404(Product.objects.select_for_update(), pk=product_id)
    if product.status != Product.Status.ACTIVE or not (product.sku or "").strip():
        raise ProductMappingError(
            "inventory_product_not_linkable", "只能关联已启用且有内部 SKU 的商品。",
        )
    return product


def _mapping_conflict(error):
    if is_unique_constraint_violation(error):
        raise ProductMappingError(
            "inventory_mapping_conflict", "本站点的外部 SKU 或内部商品已关联，请先核对现有映射。",
        ) from error
    raise error


def _log(mapping, action, label, changes, *, operator, audit_context):
    create_operation_log(
        operator=operator,
        module="inventory",
        action=f"inventory_mappings.{action}",
        action_name=label,
        target_type="inventory_product_mapping",
        target_id=mapping.pk,
        target_name=mapping.external_sku,
        changes={"site_id": mapping.site_id, "external_sku": mapping.external_sku, **changes},
        audit_context=audit_context,
    )


@transaction.atomic
def create_product_mapping(*, source_id, record_id, product_id, operator, audit_context):
    """从当前账号能看到的库存行取 SKU，避免把手填的 SKU 关联到错误站点。"""
    source = get_object_or_404(visible_stock_sources(), pk=source_id)
    account = get_adapter(source.connection.adapter, source.connection.credential_profile).account_fingerprint
    source = lock_current_stock_source(source, account)
    if source.site_id is None:
        raise ProductMappingError(
            "inventory_mapping_site_required", "仓库来源需要先关联平台站点。",
        )
    scope = stock_scope_fingerprint(source, account)
    record = get_object_or_404(
        InventoryStockRecord, pk=record_id, snapshot__source=source,
        snapshot__account_fingerprint=scope,
    )
    if not record.external_sku.strip():
        raise ProductMappingError("inventory_mapping_invalid_sku", "这条库存记录没有可关联的 SKU。")
    product = _get_linkable_product(product_id)
    try:
        mapping = InventoryProductMapping.objects.create(
            site_id=source.site_id,
            connection_id=source.connection_id,
            account_fingerprint=account,
            external_sku=record.external_sku,
            external_sku_key=sha256(record.external_sku.encode()).hexdigest(),
            product=product,
        )
    except IntegrityError as error:
        _mapping_conflict(error)
    _log(
        mapping, "create", "关联库存商品", {"product_id": product.pk},
        operator=operator, audit_context=audit_context,
    )
    return mapping


@transaction.atomic
def update_product_mapping(*, mapping_id, product_id, operator, audit_context):
    """改绑只换内部商品，原来的外部 SKU 和站点仍然保留。"""
    mapping = get_object_or_404(InventoryProductMapping.objects.select_for_update(), pk=mapping_id)
    previous_id = mapping.product_id
    if previous_id == product_id:
        return mapping
    product = _get_linkable_product(product_id)
    mapping.product = product
    try:
        mapping.save(update_fields=["product", "updated_at"])
    except IntegrityError as error:
        _mapping_conflict(error)
    _log(
        mapping, "update", "改绑库存商品",
        {"product_id": {"before": previous_id, "after": product.pk}},
        operator=operator, audit_context=audit_context,
    )
    return mapping


@transaction.atomic
def delete_product_mapping(*, mapping_id, operator, audit_context):
    """站点停用后也能解除关系，免得商品一直删不了。"""
    mapping = get_object_or_404(InventoryProductMapping.objects.select_for_update(), pk=mapping_id)
    _log(
        mapping, "delete", "解除库存商品关联", {"product_id": mapping.product_id},
        operator=operator, audit_context=audit_context,
    )
    mapping.delete()
