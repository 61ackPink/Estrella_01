"""
-*- coding: utf-8 -*-
@File  : __init__.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 集中导出库存路由使用的视图
"""

from apps.inventory.api.views.connection import (
    ConnectionDetailView,
    ConnectionListView,
    ConnectionTestView,
    WarehouseSyncConfirmView,
    WarehouseSyncPreviewView,
)
from apps.inventory.api.views.provider import (
    ProviderDetailView,
    ProviderListView,
)
from apps.inventory.api.views.live_stock import LiveStockListView, LiveStockProductDetailView
from apps.inventory.api.views.site import (
    SiteDetailView,
    SiteListView,
)
from apps.inventory.api.views.product_mapping import MappingDetailView, MappingListView
from apps.inventory.api.views.stock import (
    StockNavigationView,
    StockRecordDetailView,
    StockRecordListView,
    StockRefreshView,
    StockSourceListView,
)
from apps.inventory.api.views.stock_summary import StockSummaryView
from apps.inventory.api.views.stock_export import StockDetailExportView
from apps.inventory.api.views.stock_source import (
    StockSourceRefreshScheduleView,
    StockSourceSettingsDetailView,
    StockSourceSettingsListView,
)
from apps.inventory.api.views.summary_dataset import (
    SummaryDatasetCreateView,
    SummaryDatasetDetailView,
    SummaryDatasetExportView,
)


__all__ = [
    "ConnectionDetailView",
    "ConnectionListView",
    "ConnectionTestView",
    "LiveStockListView",
    "LiveStockProductDetailView",
    "WarehouseSyncConfirmView",
    "WarehouseSyncPreviewView",
    "MappingDetailView",
    "MappingListView",
    "ProviderDetailView",
    "ProviderListView",
    "SiteDetailView",
    "SiteListView",
    "StockRecordDetailView",
    "StockDetailExportView",
    "StockNavigationView",
    "StockRecordListView",
    "StockRefreshView",
    "StockSourceListView",
    "StockSourceRefreshScheduleView",
    "StockSourceSettingsDetailView",
    "StockSourceSettingsListView",
    "StockSummaryView",
    "SummaryDatasetCreateView",
    "SummaryDatasetDetailView",
    "SummaryDatasetExportView",
]
