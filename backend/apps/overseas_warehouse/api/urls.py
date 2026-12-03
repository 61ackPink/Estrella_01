"""
-*- coding: utf-8 -*-
@File  : urls.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 海外仓接入 API 路由
"""

from django.urls import path

from apps.overseas_warehouse.api.views.bundle_sync import BundleSyncView
from apps.overseas_warehouse.api.views.connection import ConnectionDetailView, ConnectionListCreateView
from apps.overseas_warehouse.api.views.connection_test import ConnectionTestView
from apps.overseas_warehouse.api.views.connection_warehouses import (
    ConnectionWarehousesView, WarehouseStatusView, WarehouseSyncView,
)
from apps.overseas_warehouse.api.views.inventory_defaults import ConnectionInventoryDefaultsView, InventoryDefaultsView
from apps.overseas_warehouse.api.views.web_account import ConnectionWebAccountTestView, ConnectionWebAccountView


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
    # 在当前连接下首次配置或替换网页采集账号。
    path(
        "connections/<int:connection_id>/web-account/",
        ConnectionWebAccountView.as_view(),
        name="connection-web-account",
    ),
    # 用已保存的网页账号登录一次，核对网页采集凭据是否可用。
    path(
        "connections/<int:connection_id>/web-account/test/",
        ConnectionWebAccountTestView.as_view(),
        name="connection-web-account-test",
    ),
    # 用已保存的凭据验证能否获取服务商 Token。
    path("connections/<int:connection_id>/test/", ConnectionTestView.as_view(), name="connection-test"),
    # 配置页按连接读取上次同步的仓库清单。
    path(
        "connections/<int:connection_id>/warehouses/",
        ConnectionWarehousesView.as_view(),
        name="connection-warehouses",
    ),
    path("connections/<int:connection_id>/warehouses/sync/", WarehouseSyncView.as_view(), name="warehouse-sync"),
    # 按该连接的网页账号同步组合关系。
    path("connections/<int:connection_id>/bundles/sync/", BundleSyncView.as_view(), name="bundle-sync"),
    # 保存当前账号下单个仓库的启用开关。
    path(
        "connections/<int:connection_id>/warehouses/status/",
        WarehouseStatusView.as_view(),
        name="warehouse-status",
    ),
]
