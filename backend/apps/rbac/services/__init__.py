"""
-*- coding: utf-8 -*-
@File  : __init__.py
@Author: 61ackPink
@Time  : 2026/11/03
@Desc  : RBAC业务统一导出
"""

from apps.rbac.services.page_service import (
    create_page,
    delete_page,
    get_page_tree,
    update_page,
)
from apps.rbac.services.permission_service import (
    create_permission,
    delete_permission,
    update_permission,
)
from apps.rbac.services.role_service import (
    create_role,
    delete_role,
    update_role,
)
from apps.rbac.services.role_authorization_service import (
    get_role_authorization_data,
    update_role_authorization,
)

__all__ = [
    "create_role",
    "create_page",
    "create_permission",
    "delete_page",
    "delete_permission",
    "delete_role",
    "get_page_tree",
    "get_role_authorization_data",
    "update_page",
    "update_permission",
    "update_role",
    "update_role_authorization",
]
