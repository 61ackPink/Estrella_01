"""
-*- coding: utf-8 -*-
@File  : urls.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 登记实时库存和海外仓配置接口
"""

from django.urls import path

from apps.inventory.api.views import LiveStockExportView, LiveStockListView, LiveStockProductDetailView
from apps.overseas_warehouse.api.urls import urlpatterns as warehouse_urlpatterns


app_name = "inventory"
urlpatterns = [
    path("stock/", LiveStockListView.as_view(), name="stock-live-list"),
    path("stock/export/", LiveStockExportView.as_view(), name="stock-live-export"),
    path("products/detail/", LiveStockProductDetailView.as_view(), name="stock-erp-product-detail"),
    # 配置和选仓由海外仓维护，前端继续用原来的库存 API 地址。
    *warehouse_urlpatterns,
]
