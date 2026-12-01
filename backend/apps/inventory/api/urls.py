"""
-*- coding: utf-8 -*-
@File  : urls.py
@Author: 61ackPink
@Time  : 2026/12/01
@Desc  : 挂载实时库存接口
"""

from django.urls import path

from apps.inventory.api.views.stock import StockFirstPageView
from apps.inventory.api.views.stock_options import StockConnectionOptionsView, StockWarehouseOptionsView


app_name = "inventory"

urlpatterns = [
    # 先加载账号，选中后再读取该账号下可用的仓库。
    path("options/", StockConnectionOptionsView.as_view(), name="stock-connection-options"),
    path(
        "connections/<int:connection_id>/warehouses/",
        StockWarehouseOptionsView.as_view(),
        name="stock-warehouse-options",
    ),
    # 查选定仓库的实时库存第一页。
    path("stock/", StockFirstPageView.as_view(), name="stock-first-page"),
]
