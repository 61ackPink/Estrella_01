"""
-*- coding: utf-8 -*-
@File  : urls.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 海外仓接入 API 路由
"""

from django.urls import path

from apps.overseas_warehouse.api.views.connection import ConnectionDetailView, ConnectionListCreateView
from apps.overseas_warehouse.api.views.connection_test import ConnectionTestView
from apps.overseas_warehouse.api.views.connection_warehouses import ConnectionWarehousesView, WarehouseStatusView
from apps.overseas_warehouse.api.views.inventory_defaults import ConnectionInventoryDefaultsView, InventoryDefaultsView
from apps.overseas_warehouse.api.views.warehouse_binding import WarehouseBindingListCreateView


app_name = "overseas_warehouse"

urlpatterns = [
    # 库存页的平台默认账号。
    path("inventory-defaults/", InventoryDefaultsView.as_view(), name="inventory-defaults"),
    # 指定账号的默认地区和仓库。
    path(
        "connections/<int:connection_id>/inventory-defaults/",
        ConnectionInventoryDefaultsView.as_view(),
        name="connection-inventory-defaults",
    ),
    # 分页查看连接或新建连接。
    path("connections/", ConnectionListCreateView.as_view(), name="connection-list-create"),
    # 按编号查看、修改或删除连接。
    path("connections/<int:connection_id>/", ConnectionDetailView.as_view(), name="connection-update"),
    # 用已保存的凭据验证元仓授权和仓库读取权限。
    path("connections/<int:connection_id>/test/", ConnectionTestView.as_view(), name="connection-test"),
    # 配置页按连接读取账号开通的仓库。
    path(
        "connections/<int:connection_id>/warehouses/",
        ConnectionWarehousesView.as_view(),
        name="connection-warehouses",
    ),
    # 保存当前账号下单个仓库的启用开关。
    path(
        "connections/<int:connection_id>/warehouses/status/",
        WarehouseStatusView.as_view(),
        name="warehouse-status",
    ),
    # 查本地已绑定的仓库，或保存管理员本次选择的仓库。
    path(
        "connections/<int:connection_id>/warehouse-bindings/",
        WarehouseBindingListCreateView.as_view(),
        name="warehouse-binding-list-create",
    ),
]
