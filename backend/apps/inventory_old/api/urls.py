"""
-*- coding: utf-8 -*-
@File  : urls.py
@Author: 61ackPink
@Time  : 2026/12/01
@Desc  : 挂载实时库存接口
"""

from django.urls import path

from apps.inventory_old.api.views.bundle_stock import BundleStockDetailView, BundleStockListView
from apps.inventory_old.api.views.product_detail import InventoryProductDetailView
from apps.inventory_old.api.views.stock import FullWarehouseStockView, StockPageView
from apps.inventory_old.api.views.stock_options import StockConnectionOptionsView, StockWarehouseOptionsView


app_name = "inventory_old"

urlpatterns = [
    # 先加载账号，选中后再读取该账号下可用的仓库。
    path("options/", StockConnectionOptionsView.as_view(), name="stock-connection-options"),
    path(
        "connections/<int:connection_id>/warehouses/",
        StockWarehouseOptionsView.as_view(),
        name="stock-warehouse-options",
    ),
    # 直接读取选中仓库的指定页。
    path("stock/", StockPageView.as_view(), name="stock"),
    # 整仓接口供前端拿齐后做本地搜索和分页。
    path("stock/all/", FullWarehouseStockView.as_view(), name="warehouse-stock"),
    # 点击库存行时按当前连接和客户 SKU 读商品资料。
    path(
        "connections/<int:connection_id>/product-detail/",
        InventoryProductDetailView.as_view(),
        name="product-detail",
    ),
    # 按连接和仓库查当前页的组合，顺带返回每个组合的可组套数。
    path("bundles/", BundleStockListView.as_view(), name="bundle-list"),
    # 打开一条组合时，再查它的子件在当前仓库各有多少库存。
    path("bundle-detail/", BundleStockDetailView.as_view(), name="bundle-detail"),
]
