"""
-*- coding: utf-8 -*-
@File  : stock_query.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 查询当前仓库和账号范围内已保存的库存
"""

from apps.overseas_warehouse.providers.registry import get_adapter
from apps.inventory.services.stock_scope import stock_scope_fingerprint


def scoped_stock_snapshots(source):
    """用本机配置确认账号范围，这一步不会向 ERP 发送请求。"""
    account = get_adapter(source.connection.adapter, source.connection.credential_profile).account_fingerprint
    scope = stock_scope_fingerprint(source, account)
    return source.snapshots.filter(account_fingerprint=scope)


def filter_stock_records(queryset, *, keyword="", availability=None, low_stock_threshold=None):
    """筛选快照明细，缺失数量有单独选项。"""
    if keyword:
        queryset = queryset.filter(external_sku__icontains=keyword)
    conditions = {
        "positive": {"available__gt": 0},
        "zero": {"available": 0},
        "negative": {"available__lt": 0},
        "unknown": {"available__isnull": True},
        "low": {"available__gt": 0, "available__lt": low_stock_threshold},
    }
    if availability:
        queryset = queryset.filter(**conditions[availability])
    return queryset
