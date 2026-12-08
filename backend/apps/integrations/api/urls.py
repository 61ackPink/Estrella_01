"""
-*- coding: utf-8 -*-
@File  : urls.py.py
@Author: 61ackPink
@Time : 2026/12/8 11:14
@Desc : integrations的路由
"""
from django.urls import path

from apps.integrations.api.views.connection import ConnectionDetailView, ConnectionView
from apps.integrations.api.views.connection_check import ConnectionTestView


app_name = "integrations"

urlpatterns = [
    # 第三方连接：创建，查看列表
    path("connections/", ConnectionView.as_view(), name="connection"),
    # 连接详情
    path("connections/<int:connection_id>/", ConnectionDetailView.as_view(), name="connection-detail",),
    # 测试已保存的连接凭据
    path("connections/<int:connection_id>/test/", ConnectionTestView.as_view(), name="connection-test"),
]
