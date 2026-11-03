"""
-*- coding: utf-8 -*-
@File  : __init__.py
@Author: 61ackPink
@Time  : 2026/11/03
@Desc  : RBAC序列化器统一导出
"""

from apps.rbac.api.serializers.page import (
    PageInfoSerializer,
    PageQuerySerializer,
)
from apps.rbac.api.serializers.role import (
    RoleCreateSerializer,
    RoleInfoSerializer,
    RoleQuerySerializer,
    RoleUpdateSerializer,
)

__all__ = [
    "PageInfoSerializer",
    "PageQuerySerializer",
    "RoleCreateSerializer",
    "RoleInfoSerializer",
    "RoleQuerySerializer",
    "RoleUpdateSerializer",
]
