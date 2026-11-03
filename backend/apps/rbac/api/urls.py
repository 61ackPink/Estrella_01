"""
-*- coding: utf-8 -*-
@File  : urls.py
@Author: 61ackPink
@Time  : 2026/10/22
@Desc  : RBAC 模块 API 路由
"""

from django.urls import path

from apps.rbac.api.views import RoleListView

app_name = "rbac"

urlpatterns = [
    # 查看角色列表
    path("roles/", RoleListView.as_view(), name="role-list"),
]
