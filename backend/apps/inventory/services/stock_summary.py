"""
-*- coding: utf-8 -*-
@File  : stock_summary.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 根据已确认的映射汇总同口径仓库快照
"""

from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal, localcontext
from itertools import batched

from django.db.models import Exists, F, OuterRef, Prefetch, Q, Window
from django.db.models.functions import RowNumber

from apps.overseas_warehouse.providers.contracts.errors import ERPConnectionError
from apps.overseas_warehouse.providers.registry import get_adapter
from apps.inventory.models import (
    InventoryProductMapping,
    InventoryStockRecord,
    InventoryStockSnapshot,
)
from apps.overseas_warehouse.models import InventoryConnection
from apps.overseas_warehouse.services.warehouse_scope import visible_stock_sources
from apps.inventory.services.stock_scope import stock_scope_fingerprint
from apps.products.models import Product


QUANTITIES = ("total", "available", "waiting_for_shelf")


class SummarySourceLimitExceeded(Exception):
    """筛选范围内需要查询的仓库太多。"""


@dataclass(frozen=True)
class StockSummaryCapture:
    rows: list
    source_versions: list


def summary_products(*, provider_id=None, site_id=None, keyword=""):
    """先分页查有映射的商品，再读取这一页商品用到的仓库。"""
    mappings = InventoryProductMapping.objects.filter(
        site__is_active=True,
        connection__is_active=True,
        connection__provider__is_active=True,
        site__provider_id=F("connection__provider_id"),
    )
    if provider_id is not None:
        mappings = mappings.filter(site__provider_id=provider_id)
    if site_id is not None:
        mappings = mappings.filter(site_id=site_id)

    products = Product.objects.filter(Exists(mappings.filter(product_id=OuterRef("pk"))))
    if keyword:
        products = products.filter(
            Q(sku__icontains=keyword)
            | Q(name_zh__icontains=keyword)
            | Exists(mappings.filter(product_id=OuterRef("pk"), external_sku__icontains=keyword)),
        )
    return products.order_by("sku", "id").prefetch_related(Prefetch(
        "inventory_mappings", queryset=mappings, to_attr="summary_mappings",
    ))


def _warehouse_sources(products):
    groups = {
        (mapping.site_id, mapping.connection_id)
        for product in products for mapping in product.summary_mappings
    }
    if not groups:
        return {}

    sources_by_group = defaultdict(list)
    sources = visible_stock_sources().filter(
        site_id__in={site_id for site_id, _ in groups},
        connection_id__in={connection_id for _, connection_id in groups},
    )
    for source in sources:
        group = (source.site_id, source.connection_id)
        if group in groups:
            sources_by_group[group].append(source)
    return sources_by_group


def _current_accounts(sources_by_group):
    accounts = {}
    for sources in sources_by_group.values():
        for source in sources:
            if source.connection_id in accounts:
                continue
            # 目前只有元仓这组字段的统计口径已接入。这里只读本机配置，不访问 ERP。
            account = None
            if source.connection.adapter == InventoryConnection.Adapter.YUANCANG:
                try:
                    connection = source.connection
                    account = get_adapter(connection.adapter, connection.credential_profile).account_fingerprint
                except ERPConnectionError:
                    pass
            accounts[source.connection_id] = account
    return accounts


def _latest_snapshots(source_scopes):
    snapshots = {}
    for batch in batched(source_scopes.items(), 100):
        conditions = Q()
        for source_id, scope in batch:
            conditions |= Q(source_id=source_id, account_fingerprint=scope)
        # 先排除不属于当前账号的快照，再在每个仓库中挑最新的一份。
        queryset = InventoryStockSnapshot.objects.filter(conditions).annotate(
            row_number=Window(
                expression=RowNumber(),
                partition_by=[F("source_id")],
                order_by=[F("fetched_at").desc(), F("id").desc()],
            ),
        ).filter(row_number=1).order_by().only("id", "source", "fetched_at", "last_fallback_at")
        snapshots.update((snapshot.source_id, snapshot) for snapshot in queryset)
    return snapshots


def _matching_rows(snapshots, wanted):
    rows = {}
    for batch in batched(snapshots.values(), 100):
        queryset = InventoryStockRecord.objects.filter(
            snapshot_id__in=[snapshot.id for snapshot in batch],
            external_sku__in={sku for _, sku in wanted},
        ).order_by().values_list("snapshot_id", "external_sku", "external_site_code", *QUANTITIES)

        for snapshot_id, sku, site_code, *quantities in queryset.iterator():
            key = (snapshot_id, sku)
            # 数据库搜索可能忽略大小写，映射按原始 SKU 再核对一次。
            if key not in wanted:
                continue
            if key in rows:
                rows[key] = None
            else:
                rows[key] = (site_code, quantities)
    return rows


def build_stock_summaries(products):
    return capture_stock_summaries(products).rows


def capture_stock_summaries(products, *, source_limit=None):
    sources_by_group = _warehouse_sources(products)
    if source_limit is not None and sum(map(len, sources_by_group.values())) > source_limit:
        raise SummarySourceLimitExceeded
    accounts = _current_accounts(sources_by_group)
    requested = {}
    source_scopes = {}

    for product in products:
        product_sources = []
        missing_mapping_sources = 0
        for mapping in product.summary_mappings:
            sources = sources_by_group.get((mapping.site_id, mapping.connection_id), ())
            if not sources:
                missing_mapping_sources += 1
            account = accounts.get(mapping.connection_id)
            for source in sources:
                product_sources.append((source, account, mapping))
                if account and account == mapping.account_fingerprint:
                    source_scopes[source.pk] = stock_scope_fingerprint(source, account)
        requested[product.pk] = (product_sources, missing_mapping_sources)

    snapshots = _latest_snapshots(source_scopes)
    wanted = {
        (snapshots[source.pk].pk, mapping.external_sku)
        for product_sources, _ in requested.values()
        for source, account, mapping in product_sources
        if source.pk in snapshots and account == mapping.account_fingerprint
    }
    rows = _matching_rows(snapshots, wanted)
    summaries = [
        _summarize_product(product, *requested[product.pk], snapshots, rows)
        for product in products
    ]
    # 只记录这次选中的快照，后续仓库刷新不会改掉这份版本。
    return StockSummaryCapture(rows=summaries, source_versions=[
        {"source_id": source_id, "snapshot_id": snapshot.pk, "scope": source_scopes[source_id]}
        for source_id, snapshot in sorted(snapshots.items())
    ])


def _summarize_product(product, sources, unconfigured, snapshots, rows):
    expected = len(sources)
    matched = 0
    ambiguous = 0
    counts = dict.fromkeys(QUANTITIES, 0)
    totals = dict.fromkeys(QUANTITIES, Decimal(0))
    fetched_times = []
    fallback_count = 0

    # 同一个账号和仓库可能被配置两次，两个来源都先排除，免得库存翻倍。
    warehouse_keys = Counter(
        (account, source.warehouse_code)
        for source, account, _ in sources if account
    )
    with localcontext() as context:
        context.prec = 40
        for source, account, mapping in sources:
            if account and warehouse_keys[account, source.warehouse_code] > 1:
                ambiguous += 1
                continue
            snapshot = snapshots.get(source.pk)
            if not snapshot or account != mapping.account_fingerprint:
                continue
            key = (snapshot.pk, mapping.external_sku)
            if key not in rows:
                continue
            entry = rows[key]
            if entry is None:
                ambiguous += 1
                continue
            site_code, quantities = entry
            if source.external_site_code and source.external_site_code != site_code:
                ambiguous += 1
                continue
            matched += 1
            if any(value is not None for value in quantities):
                fetched_times.append(snapshot.fetched_at)
                fallback_count += int(snapshot.last_fallback_at is not None)
            for name, value in zip(QUANTITIES, quantities):
                if value is not None:
                    totals[name] += value
                    counts[name] += 1

    data_status = "no_data"
    if any(counts.values()):
        data_status = "complete" if not unconfigured and all(
            count == expected for count in counts.values()
        ) else "partial"

    return {
        "product_id": product.pk,
        "product_sku": product.sku,
        "product_name": product.name_zh,
        "product_status": product.status,
        "data_status": data_status,
        "totals": {name: format(totals[name], "f") if counts[name] else None for name in QUANTITIES},
        "metric_source_counts": counts,
        "expected_source_count": expected,
        "matched_source_count": matched,
        "ambiguous_source_count": ambiguous,
        "unconfigured_mapping_count": unconfigured,
        "oldest_fetched_at": min(fetched_times, default=None),
        "newest_fetched_at": max(fetched_times, default=None),
        "fallback_source_count": fallback_count,
    }
