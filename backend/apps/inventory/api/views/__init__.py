"""
-*- coding: utf-8 -*-
@File  : __init__.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 集中导出库存路由使用的视图
"""

from apps.inventory.api.views.live_stock import LiveStockListView, LiveStockProductDetailView
from apps.inventory.api.views.product_mapping import MappingDetailView, MappingListView
from apps.inventory.api.views.stock import (
    StockRecordDetailView,
    StockRecordListView,
    StockRefreshView,
    StockSourceListView,
)
from apps.inventory.api.views.stock_summary import StockSummaryView
from apps.inventory.api.views.stock_export import StockDetailExportView
from apps.inventory.api.views.refresh_schedule import StockSourceRefreshScheduleView
from apps.inventory.api.views.summary_dataset import (
    SummaryDatasetCreateView,
    SummaryDatasetDetailView,
    SummaryDatasetExportView,
)


__all__ = [
    "LiveStockListView",
    "LiveStockProductDetailView",
    "MappingDetailView",
    "MappingListView",
    "StockRecordDetailView",
    "StockDetailExportView",
    "StockRecordListView",
    "StockRefreshView",
    "StockSourceListView",
    "StockSourceRefreshScheduleView",
    "StockSummaryView",
    "SummaryDatasetCreateView",
    "SummaryDatasetDetailView",
    "SummaryDatasetExportView",
]
