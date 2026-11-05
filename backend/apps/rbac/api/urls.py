"""
-*- coding: utf-8 -*-
@File  : urls.py
@Author: 61ackPink
@Time  : 2026/10/22
@Desc  : RBAC模块API路由
"""

from django.urls import path

from apps.rbac.api.views import (
    PageDetailView,
    PageListCreateView,
    PageTreeView,
    PermissionDetailView,
    PermissionListCreateView,
    RoleDetailView,
    RoleListCreateView,
    RoleAuthorizationView,
    UserAccessView,
)


app_name = "rbac"

urlpatterns = [
    # 查看当前用户的页面和操作权限
    path("access/", UserAccessView.as_view(), name="user-access"),

    # 查看和创建角色
    path("roles/", RoleListCreateView.as_view(), name="role-list-create"),

    # 查看和修改角色
    path("roles/<int:role_id>/", RoleDetailView.as_view(), name="role-detail"),

    # 查看角色授权
    path("roles/<int:role_id>/authorization/", RoleAuthorizationView.as_view(), name="role-authorization"),

    # 查看页面列表
    path("pages/", PageListCreateView.as_view(), name="page-list-create"),

    # 查看页面树
    path("pages/tree/", PageTreeView.as_view(), name="page-tree"),

    # 查看和修改页面
    path("pages/<int:page_id>/", PageDetailView.as_view(), name="page-detail"),

    # 查看操作权限列表
    path("permissions/", PermissionListCreateView.as_view(), name="permission-list-create"),

    # 查看和修改操作权限
    path("permissions/<int:permission_id>/", PermissionDetailView.as_view(), name="permission-detail"),
]
