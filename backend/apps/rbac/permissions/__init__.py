"""
-*- coding: utf-8 -*-
@File  : __init__.py
@Author: 61ackPink
@Time  : 2026/11/04
@Desc  : RBAC接口权限统一导出
"""

from apps.rbac.permissions.rbac_permission import HasRBACPermission

__all__ = [
    "HasRBACPermission",
]
