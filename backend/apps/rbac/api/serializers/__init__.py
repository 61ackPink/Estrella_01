"""
-*- coding: utf-8 -*-
@File  : __init__.py
@Author: 61ackPink
@Time  : 2026/11/03
@Desc  : RBAC序列化器统一导出
"""

from apps.rbac.api.serializers.page import (
    PageCreateSerializer,
    PageInfoSerializer,
    PageQuerySerializer,
    PageTreeSerializer,
    PageUpdateSerializer,
)
from apps.rbac.api.serializers.permission import (
    PermissionCreateSerializer,
    PermissionInfoSerializer,
    PermissionQuerySerializer,
    PermissionUpdateSerializer,
)
from apps.rbac.api.serializers.role import (
    RoleCreateSerializer,
    RoleInfoSerializer,
    RoleQuerySerializer,
    RoleUpdateSerializer,
)
from apps.rbac.api.serializers.role_authorization import (
    RoleAuthorizationInfoSerializer,
    RoleAuthorizationUpdateSerializer,
)
from apps.rbac.api.serializers.user_access import (
    UserAccessSerializer,
)

__all__ = [
    "PageCreateSerializer",
    "PageInfoSerializer",
    "PageQuerySerializer",
    "PageTreeSerializer",
    "PageUpdateSerializer",
    "PermissionCreateSerializer",
    "PermissionInfoSerializer",
    "PermissionQuerySerializer",
    "PermissionUpdateSerializer",
    "RoleCreateSerializer",
    "RoleInfoSerializer",
    "RoleQuerySerializer",
    "RoleUpdateSerializer",
    "RoleAuthorizationInfoSerializer",
    "RoleAuthorizationUpdateSerializer",
    "UserAccessSerializer",
]
