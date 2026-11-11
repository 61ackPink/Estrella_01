"""
-*- coding: utf-8 -*-
@File  : urls.py
@Author: 61ackPink
@Time  : 2026/11/11
@Desc  : 操作日志模块 API 路由
"""

from django.urls import path

from apps.audit.api.views import (
    OperationLogDetailView,
    OperationLogListView,
)


app_name = "audit"

urlpatterns = [
    # 查看操作日志列表
    path("logs/", OperationLogListView.as_view(), name="operation-log-list"),

    # 查看操作日志详情
    path("logs/<int:log_id>/", OperationLogDetailView.as_view(), name="operation-log-detail"),
]
