"""
-*- coding: utf-8 -*-
@File  : urls.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 海外仓接入 API 路由
"""

from django.urls import path

from apps.overseas_warehouse.api.views.connection import ConnectionListCreateView, ConnectionUpdateView


app_name = "overseas_warehouse"

urlpatterns = [
    # 分页查看连接或新建连接。
    path("connections/", ConnectionListCreateView.as_view(), name="connection-list-create"),
    # 修改连接普通资料或整组替换凭据。
    path("connections/<int:connection_id>/", ConnectionUpdateView.as_view(), name="connection-update"),
]
