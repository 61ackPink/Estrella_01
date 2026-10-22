"""
-*- coding: utf-8 -*-
@File  : __init__.py
@Author: 61ackPink
@Time  : 2026/10/22
@Desc  : RBAC 模型统一导出
"""

from .page import Page
from .role import Role
from .role_page import RolePage

__all__ = [
    "Page",
    "Role",
    "RolePage",
]