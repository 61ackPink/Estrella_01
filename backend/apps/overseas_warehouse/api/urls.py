"""
-*- coding: utf-8 -*-
@File  : urls.py
@Author: 61ackPink
@Time  : 2026/11/29
@Desc  : 登记海外仓配置和选仓路由
"""

from django.urls import path

from apps.overseas_warehouse.api.views.connection import (
    ConnectionDetailView,
    ConnectionListView,
    ConnectionTestView,
    WarehouseSyncConfirmView,
    WarehouseSyncPreviewView,
)
from apps.overseas_warehouse.api.views.navigation import StockNavigationView
from apps.overseas_warehouse.api.views.provider import (
    ProviderDetailView,
    ProviderListView,
)
from apps.overseas_warehouse.api.views.site import (
    SiteDetailView,
    SiteListView,
)
from apps.overseas_warehouse.api.views.stock_source import (
    StockSourceSettingsDetailView,
    StockSourceSettingsListView,
)


urlpatterns = [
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
    # 管理员登记仓库、调整站点。
    path("stock-source-settings/", StockSourceSettingsListView.as_view(), name="stock-source-settings-list"),
    path(
        "stock-source-settings/<int:source_id>/",
        StockSourceSettingsDetailView.as_view(),
        name="stock-source-settings-detail",
    ),
    # 查询商品前，先选服务商、站点和仓库。
    path("stock-sources/navigation/", StockNavigationView.as_view(), name="stock-navigation"),
]
