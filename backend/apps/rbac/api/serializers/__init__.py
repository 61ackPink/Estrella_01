"""
-*- coding: utf-8 -*-
@File  : __init__.py
@Author: 61ackPink
@Time  : 2026/11/03
@Desc  : RBAC 序列化器统一导出
"""

from apps.rbac.api.serializers.role import (
    RoleInfoSerializer,
    RoleQuerySerializer,
)

__all__ = [
    "RoleInfoSerializer",
    "RoleQuerySerializer",
]
