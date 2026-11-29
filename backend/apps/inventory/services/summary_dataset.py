"""
-*- coding: utf-8 -*-
@File  : summary_dataset.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 生成并读取固定的跨仓库存汇总
"""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone

from apps.overseas_warehouse.providers.contracts.errors import ERPConnectionError
from apps.overseas_warehouse.providers.registry import get_adapter
from apps.inventory.models import InventorySummaryDataset
from apps.overseas_warehouse.services.warehouse_scope import visible_stock_sources
from apps.inventory.services.stock_scope import stock_scope_fingerprint
from apps.inventory.services.stock_status import summary_availability_status
from apps.inventory.services.stock_summary import (
    SummarySourceLimitExceeded,
    capture_stock_summaries,
    summary_products,
)


DATASET_TTL = timedelta(minutes=30)
MAX_PRODUCTS = 1000
MAX_SOURCES = 200
MAX_MAPPINGS = 5000
MAX_ACTIVE_DATASETS = 12
SUMMARY_TIMESTAMPS = ("oldest_fetched_at", "newest_fetched_at")


class SummaryDatasetError(Exception):
    def __init__(self, code, message, status_code):
        super().__init__(message)
        self.code = code
        self.status_code = status_code


def _check_create_limit(owned, now):
    if owned.filter(expires_at__gt=now).count() >= MAX_ACTIVE_DATASETS:
        raise SummaryDatasetError(
            "inventory_dataset_limit_reached", "有效数据集数量已达上限，请稍后再试。", 429,
        )


def create_summary_dataset(*, owner, filters):
    """一次算完并保存。翻页直接用保存结果，避免仓库更新后数字变化。"""
    owned = InventorySummaryDataset.objects.filter(owner=owner)
    _check_create_limit(owned, timezone.now())

    query_filters = dict(filters)
    threshold = query_filters.pop("low_stock_threshold", None)
    status_filter = query_filters.pop("availability_status", None)
    products = list(summary_products(**query_filters)[:MAX_PRODUCTS + 1])
    if len(products) > MAX_PRODUCTS:
        raise SummaryDatasetError(
            "inventory_dataset_too_large", "商品超过 1000 个，请缩小查询范围。", 400,
        )
    if sum(len(product.summary_mappings) for product in products) > MAX_MAPPINGS:
        raise SummaryDatasetError(
            "inventory_dataset_too_large", "商品映射超过 5000 条，请缩小查询范围。", 400,
        )
    try:
        capture = capture_stock_summaries(products, source_limit=MAX_SOURCES)
    except SummarySourceLimitExceeded:
        raise SummaryDatasetError(
            "inventory_dataset_too_large", "仓库超过 200 个，请缩小查询范围。", 400,
        ) from None

    for row in capture.rows:
        row["availability_status"] = summary_availability_status(row, threshold)
        for field in SUMMARY_TIMESTAMPS:
            if row[field] is not None:
                row[field] = timezone.localtime(row[field]).isoformat()
    rows = capture.rows
    if status_filter is not None:
        rows = [row for row in rows if row["availability_status"] == status_filter]
    if threshold is not None:
        filters = {**filters, "low_stock_threshold": format(threshold, "f")}

    # 只留这次使用的映射信息。以后改绑时，也能看出当时按什么来算。
    mapping_versions = [
        {
            "mapping_id": mapping.pk, "product_id": product.pk,
            "site_id": mapping.site_id, "connection_id": mapping.connection_id,
            "external_sku": mapping.external_sku,
        }
        for product in products for mapping in product.summary_mappings
    ]
    with transaction.atomic():
        # 同一个人同时点两次时，按顺序核对上限，免得都越过限制。
        get_user_model()._default_manager.select_for_update().get(pk=owner.pk)
        now = timezone.now()
        _check_create_limit(owned, now)
        owned.filter(expires_at__lte=now).delete()
        return InventorySummaryDataset.objects.create(
            owner=owner, filters=filters, rows=rows,
            source_versions=capture.source_versions, mapping_versions=mapping_versions,
            expires_at=now + DATASET_TTL,
        )


def get_summary_dataset(*, owner, dataset_id):
    """翻页和导出共用这个入口，先核对身份及仓库范围。"""
    dataset = get_object_or_404(
        InventorySummaryDataset, pk=dataset_id, owner=owner, expires_at__gt=timezone.now(),
    )
    _check_source_versions(dataset.source_versions)
    return dataset


def _check_source_versions(versions):
    sources = visible_stock_sources().in_bulk([version["source_id"] for version in versions])
    accounts = {}
    for version in versions:
        source = sources.get(version["source_id"])
        if source is None:
            raise _scope_changed()
        if source.connection_id not in accounts:
            try:
                connection = source.connection
                accounts[source.connection_id] = get_adapter(
                    connection.adapter, connection.credential_profile,
                ).account_fingerprint
            except ERPConnectionError:
                raise _scope_changed() from None
        account = accounts[source.connection_id]
        # 新快照不会影响旧数据集。换账号、改仓库归属或停用来源时，需要重新查询。
        if stock_scope_fingerprint(source, account) != version["scope"]:
            raise _scope_changed()


def _scope_changed():
    return SummaryDatasetError(
        "inventory_dataset_scope_changed", "库存来源的账号或范围已变化，请重新生成数据集。", 409,
    )
