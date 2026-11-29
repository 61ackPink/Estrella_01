"""
-*- coding: utf-8 -*-
@File  : urls.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 库存模块路由
"""

from django.urls import path

from apps.inventory.api.views import (
    ConnectionDetailView,
    ConnectionListView,
    ConnectionTestView,
    LiveStockListView,
    LiveStockProductDetailView,
    MappingDetailView,
    MappingListView,
    ProviderDetailView,
    ProviderListView,
    SiteDetailView,
    SiteListView,
    StockDetailExportView,
    StockNavigationView,
    StockRecordDetailView,
    StockRecordListView,
    StockRefreshView,
    StockSourceListView,
    StockSourceRefreshScheduleView,
    StockSourceSettingsDetailView,
    StockSourceSettingsListView,
    StockSummaryView,
    SummaryDatasetCreateView,
    SummaryDatasetDetailView,
    SummaryDatasetExportView,
    WarehouseSyncConfirmView,
    WarehouseSyncPreviewView,
)


app_name = "inventory"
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
    # 服务商列表、创建与详情维护。
    path("providers/", ProviderListView.as_view(), name="provider-list"),
    path("providers/<int:object_id>/", ProviderDetailView.as_view(), name="provider-detail"),
    # 国家站点列表、创建与详情维护。
    path("sites/", SiteListView.as_view(), name="site-list"),
    path("sites/<int:object_id>/", SiteDetailView.as_view(), name="site-detail"),
    # 连接配置与只读连接测试。
    path("connections/", ConnectionListView.as_view(), name="connection-list"),
    path("connections/<int:object_id>/", ConnectionDetailView.as_view(), name="connection-detail"),
    path("connections/<int:object_id>/test/", ConnectionTestView.as_view(), name="connection-test"),
    path(
        "connections/<int:object_id>/warehouse-sync/preview/",
        WarehouseSyncPreviewView.as_view(),
        name="warehouse-sync-preview",
    ),
    path(
        "connections/<int:object_id>/warehouse-sync/confirm/",
        WarehouseSyncConfirmView.as_view(),
        name="warehouse-sync-confirm",
    ),
    # 仓库来源设置和库存查询分别用各自的权限。
    path("stock-source-settings/", StockSourceSettingsListView.as_view(), name="stock-source-settings-list"),
    path(
        "stock-source-settings/<int:source_id>/",
        StockSourceSettingsDetailView.as_view(),
        name="stock-source-settings-detail",
    ),
    path(
        "stock-source-settings/<int:source_id>/refresh-schedule/",
        StockSourceRefreshScheduleView.as_view(),
        name="stock-source-refresh-schedule",
    ),
    # 通过查询参数选仓，读取实时库存和 ERP 商品详情。
    path("stock/", LiveStockListView.as_view(), name="stock-live-list"),
    path("products/detail/", LiveStockProductDetailView.as_view(), name="stock-erp-product-detail"),
    # 仓库范围和已保存库存。
    path("stock-sources/", StockSourceListView.as_view(), name="stock-source-list"),
    path("stock-sources/navigation/", StockNavigationView.as_view(), name="stock-navigation"),
    path("stock-sources/<int:source_id>/refresh/", StockRefreshView.as_view(), name="stock-refresh"),
    path("stock-sources/<int:source_id>/stock/", StockRecordListView.as_view(), name="stock-record-list"),
    path("stock-sources/<int:source_id>/stock/export/", StockDetailExportView.as_view(), name="stock-detail-export"),
    path(
        "stock-sources/<int:source_id>/stock/<int:record_id>/",
        StockRecordDetailView.as_view(),
        name="stock-record-detail",
    ),
]
