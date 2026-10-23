"""
-*- coding: utf-8 -*-
@File  : __init__.py
@Author: 61ackPink
@Time  : 2026/10/23
@Desc  : 用户权限统一导出
"""

from apps.users.permissions.root_user import IsRootUser


__all__ = [
    "IsRootUser",
]