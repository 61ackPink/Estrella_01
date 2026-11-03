"""
-*- coding: utf-8 -*-
@File  : __init__.py
@Author: 61ackPink
@Time  : 2026/11/03
@Desc  : RBAC 视图统一导出
"""

from apps.rbac.api.views.role import RoleListView

__all__ = [
    "RoleListView",
]
