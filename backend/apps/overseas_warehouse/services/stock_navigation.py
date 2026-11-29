"""
-*- coding: utf-8 -*-
@File  : stock_navigation.py
@Author: 61ackPink
@Time  : 2026/11/28
@Desc  : 按服务商和站点给出下一步可选的库存范围
"""

from collections import Counter

from django.shortcuts import get_object_or_404

from apps.overseas_warehouse.models import InventoryProvider, InventorySite
from apps.overseas_warehouse.services.warehouse_scope import visible_stock_sources


def stock_navigation_options(*, provider_id=None, site_id=None):
    sources = visible_stock_sources()
    providers = InventoryProvider.objects.filter(
        pk__in=sources.order_by().values("connection__provider_id"),
    )
    data = {"provider_id": provider_id, "site_id": site_id, "unbound_warehouse_count": 0}
    if provider_id is None:
        return {
            **data, "level": "provider",
            "options": list(providers.order_by("name", "id").values("id", "code", "name")),
        }

    get_object_or_404(providers, pk=provider_id)
    sources = sources.filter(connection__provider_id=provider_id)
    sites = InventorySite.objects.filter(pk__in=sources.order_by().values("site_id"))
    if site_id is None:
        return {
            **data, "level": "site",
            "options": list(sites.order_by("name", "id").values("id", "code", "name", "country_code")),
            # 未绑定的仓库无法放到某个国家。给页面数量，便于提示管理员先去绑定。
            "unbound_warehouse_count": sources.filter(site__isnull=True).count(),
        }

    get_object_or_404(sites, pk=site_id)
    warehouses = list(sources.filter(site_id=site_id))
    codes = Counter(source.warehouse_code.casefold() for source in warehouses)
    options = []
    for source in warehouses:
        code = source.warehouse_code
        # 同一站点下不同连接可能都有同名仓库，用管理页里的连接名称和来源编号区分。
        name = f"{code}（{source.connection.name}，来源 {source.pk}）" if codes[code.casefold()] > 1 else code
        options.append({"id": source.pk, "warehouse_code": code, "name": name})
    return {**data, "level": "warehouse", "options": options}
