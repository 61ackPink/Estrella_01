"""
-*- coding: utf-8 -*-
@File  : legacy_urls.py
@Author: 61ackPink
@Time  : 2026/11/29
@Desc  : 保留给旧调用方使用的库存路由
"""

from django.urls import path

from apps.inventory.api.views import (
    MappingDetailView,
    MappingListView,
    StockDetailExportView,
    StockRecordDetailView,
    StockRecordListView,
    StockRefreshView,
    StockSourceListView,
    StockSourceRefreshScheduleView,
    StockSummaryView,
    SummaryDatasetCreateView,
    SummaryDatasetDetailView,
    SummaryDatasetExportView,
)


# 当前库存页只用实时查询。旧功能的调用还要在部署环境核对，这里继续登记。
urlpatterns = [
    # 按内部商品查看跨仓库存。
    path("stock-summary/", StockSummaryView.as_view(), name="stock-summary"),
    # 保存一次汇总，之后按同一份数据翻页。
    path("stock-summary/datasets/", SummaryDatasetCreateView.as_view(), name="summary-dataset-create"),
    path(
        "stock-summary/datasets/<uuid:dataset_id>/",
        SummaryDatasetDetailView.as_view(),
        name="summary-dataset-detail",
    ),
    path(
        "stock-summary/datasets/<uuid:dataset_id>/export/",
        SummaryDatasetExportView.as_view(),
        name="summary-dataset-export",
    ),
    # 外部 SKU 与内部商品的人工映射。
    path("product-mappings/", MappingListView.as_view(), name="product-mapping-list"),
    path("product-mappings/<int:mapping_id>/", MappingDetailView.as_view(), name="product-mapping-detail"),
    path(
        "stock-source-settings/<int:source_id>/refresh-schedule/",
        StockSourceRefreshScheduleView.as_view(),
        name="stock-source-refresh-schedule",
    ),
    # 仓库范围和已保存库存。
    path("stock-sources/", StockSourceListView.as_view(), name="stock-source-list"),
    path("stock-sources/<int:source_id>/refresh/", StockRefreshView.as_view(), name="stock-refresh"),
    path("stock-sources/<int:source_id>/stock/", StockRecordListView.as_view(), name="stock-record-list"),
    path("stock-sources/<int:source_id>/stock/export/", StockDetailExportView.as_view(), name="stock-detail-export"),
    path(
        "stock-sources/<int:source_id>/stock/<int:record_id>/",
        StockRecordDetailView.as_view(),
        name="stock-record-detail",
    ),
]
