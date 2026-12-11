"""
-*- coding: utf-8 -*-
@File  : urls.py
@Author: 61ackPink
@Time  : 2026/12/01
@Desc  : 挂载新版库存接口
"""

from django.urls import path

from apps.inventory.api.views.stock import StockView


app_name = "inventory"

urlpatterns = [
    # 读取整仓库存，供前端本地搜索。
    path("stock/", StockView.as_view(), name="stock"),
    # 获取整仓组合库存，
    # path("bundle/", BundleView.as_view(), name="bundle"),
]
