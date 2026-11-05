"""
-*- coding: utf-8 -*-
@File  : __init__.py
@Author: 61ackPink
@Time  : 2026/11/03
@Desc  : RBAC视图统一导出
"""

from apps.rbac.api.views.page import (
    PageDetailView,
    PageListCreateView,
    PageTreeView,
)
from apps.rbac.api.views.permission import (
    PermissionDetailView,
    PermissionListCreateView,
)
from apps.rbac.api.views.role import (
    RoleDetailView,
    RoleListCreateView,
)
from apps.rbac.api.views.role_authorization import (
    RoleAuthorizationView,
)
from apps.rbac.api.views.user_access import UserAccessView

__all__ = [
    "PageDetailView",
    "PageListCreateView",
    "PageTreeView",
    "PermissionDetailView",
    "PermissionListCreateView",
    "RoleDetailView",
    "RoleListCreateView",
    "RoleAuthorizationView",
    "UserAccessView",
]
