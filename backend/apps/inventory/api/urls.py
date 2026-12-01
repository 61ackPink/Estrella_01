"""
-*- coding: utf-8 -*-
@File  : urls.py
@Author: 61ackPink
@Time  : 2026/12/01
@Desc  : 挂载实时库存接口
"""

from django.urls import path

from apps.inventory.api.views.stock import StockFirstPageView


app_name = "inventory"

urlpatterns = [
    # 查选定仓库的实时库存第一页。
    path("stock/", StockFirstPageView.as_view(), name="stock-first-page"),
]
