"""
-*- coding: utf-8 -*-
@File  : urls.py
@Author: 61ackPink
@Time  : 2026/11/09
@Desc  : 仪表盘路由
"""

from django.urls import path

from apps.dashboard.api.views import DashboardSummaryView


app_name = "dashboard"

urlpatterns = [
    # 查看仪表盘汇总数据
    path("summary/", DashboardSummaryView.as_view(), name="summary"),
]
