"""
-*- coding: utf-8 -*-
@File  : urls.py
@Author: 61ackPink
@Time  : 2026/12/01
@Desc  : 挂载新版库存接口
"""

from django.urls import path

from apps.inventory.api.views.stock import StockView
from apps.inventory.api.views.bundle_sync import BundleSyncView
from apps.inventory.api.views.bundle_stock import BundleStockView

app_name = "inventory"

urlpatterns = [
    # 读取整仓库存，供前端本地搜索。
    path("stock/", StockView.as_view(), name="stock"),
    # 按第三方连接同步组合关系。
    path("connections/<int:connection_id>/bundles/sync/", BundleSyncView.as_view(), name="bundle-sync"),
    # 读取整仓组合库存和可组套数。
    path("bundles/", BundleStockView.as_view(), name="bundle-stock"),
]
