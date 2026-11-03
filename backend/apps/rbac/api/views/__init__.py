"""
-*- coding: utf-8 -*-
@File  : __init__.py
@Author: 61ackPink
@Time  : 2026/11/03
@Desc  : RBAC视图统一导出
"""

from apps.rbac.api.views.page import (
    PageListCreateView,
    PageTreeView,
)
from apps.rbac.api.views.role import (
    RoleDetailView,
    RoleListCreateView,
)

__all__ = [
    "PageListCreateView",
    "PageTreeView",
    "RoleDetailView",
    "RoleListCreateView",
]
