"""
-*- coding: utf-8 -*-
@File  : urls.py
@Author: 61ackPink
@Time  : 2026/12/8
@Desc  : 仓库管理路由
"""

from django.urls import path

from apps.warehouse.api.views.defaults import WarehouseDefaultView
from apps.warehouse.api.views.sync import WarehouseSyncView
from apps.warehouse.api.views.warehouse import WarehouseListView, WarehouseStatusView


app_name = "warehouse"

urlpatterns = [
    # 同步仓库
    path("connections/<int:connection_id>/sync/", WarehouseSyncView.as_view(), name="warehouse-sync",),
    # 查看已同步的仓库清单
    path("connections/<int:connection_id>/warehouses/", WarehouseListView.as_view(), name="warehouse-list",),
    # 修改仓库启停状态
    path("connections/<int:connection_id>/warehouses/<int:warehouse_id>/",WarehouseStatusView.as_view(),name="warehouse-status",),
    # 查看、设置和清除默认仓库
    path("connections/<int:connection_id>/defaults/", WarehouseDefaultView.as_view(), name="warehouse-default",),
]
