"""
-*- coding: utf-8 -*-
@File  : root_user.py
@Author: 61ackPink
@Time  : 2026/10/23
@Desc  : 根管理员权限
"""

from rest_framework.permissions import BasePermission


class IsRootUser(BasePermission):
    """只允许根管理员访问。"""

    message = "只有根管理员可以操作。"

    def has_permission(self, request, view):
        """检查当前用户是不是根管理员。"""
        return bool(
            request.user
            and request.user.is_root
        )