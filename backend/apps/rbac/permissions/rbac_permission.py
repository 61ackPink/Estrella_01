"""
-*- coding: utf-8 -*-
@File  : rbac_permission.py
@Author: 61ackPink
@Time  : 2026/11/04
@Desc  : RBAC接口权限检查
"""

from django.db.models import Q
from rest_framework.permissions import BasePermission


class HasRBACPermission(BasePermission):
    """根据用户角色和权限编码检查接口访问权限。"""

    message = "没有操作权限。"

    def has_permission(self, request, view):
        """检查当前用户是否拥有本次请求需要的权限。"""
        user = request.user

        if not user:
            return False

        if user.is_root:
            return True

        role = user.role

        if role is None:
            self.message = "当前用户还没有分配角色。"
            return False

        if not role.is_active:
            self.message = "当前角色已经停用。"
            return False

        permission_map = getattr(
            view,
            "permission_map",
            {},
        )
        permission_code = permission_map.get(
            request.method,
        )

        if not permission_code:
            self.message = "接口没有配置操作权限。"
            return False

        has_permission = role.permissions.filter(
            code=permission_code,
            is_active=True,
        ).filter(
            Q(page__isnull=True)
            | Q(page__is_active=True)
        ).exists()

        if not has_permission:
            self.message = "当前角色没有这个操作权限。"

        return has_permission
