"""
-*- coding: utf-8 -*-
@File  : urls.py
@Author: 61ackPink
@Time  : 2026/10/22
@Desc  : RBAC模块API路由
"""

from django.urls import path

from apps.rbac.api.views import RoleListCreateView


app_name = "rbac"

urlpatterns = [
    # 查看和创建角色
    path("roles/", RoleListCreateView.as_view(), name="role-list-create",),
]