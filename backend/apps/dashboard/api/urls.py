"""
-*- coding: utf-8 -*-
@File  : urls.py
@Author: 61ackPink
@Time  : 2026/11/09
@Desc  : 仪表盘路由
"""

from django.urls import path

from apps.dashboard.api.views import (
    DashboardOverviewView,
    ProductDashboardView,
    SystemDashboardView,
)


app_name = "dashboard"

urlpatterns = [
    # 查看综合总览
    path("overview/", DashboardOverviewView.as_view(), name="overview"),

    # 查看系统仪表盘
    path("system/", SystemDashboardView.as_view(), name="system"),

    # 查看商品仪表盘
    path("products/", ProductDashboardView.as_view(), name="products"),
]
