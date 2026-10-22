"""
-*- coding: utf-8 -*-
@File  : __init__.py
@Author: 61ackPink
@Time  : 2026/10/22
@Desc  : RBAC 模型统一导出
"""

from .page import Page
from .permission import Permission
from .role import Role
from .role_page import RolePage
from .role_permission import RolePermission

__all__ = [
    "Page",
    "Permission",
    "Role",
    "RolePage",
    "RolePermission",
]