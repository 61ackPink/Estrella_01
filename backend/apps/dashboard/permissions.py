"""
-*- coding: utf-8 -*-
@File  : permissions.py
@Author: 61ackPink
@Time  : 2026/11/10
@Desc  : 仪表盘数据查看范围
"""

from django.db.models import Q


SYSTEM_VIEW_PERMISSIONS = {
    "users.view",
    "roles.view",
    "pages.view",
    "permissions.view",
}


def get_dashboard_permission_codes(user):
    """返回当前用户有效的系统管理查看权限。"""
    if user.is_root:
        return SYSTEM_VIEW_PERMISSIONS.copy()

    role = user.role

    if role is None or not role.is_active:
        return set()

    selected_page_ids = role.pages.filter(
        is_active=True,
    ).values_list(
        "id",
        flat=True,
    )

    return set(
        role.permissions.filter(
            code__in=SYSTEM_VIEW_PERMISSIONS,
            is_active=True,
        ).filter(
            Q(page__isnull=True)
            | Q(
                page_id__in=selected_page_ids,
                page__is_active=True,
            )
        ).values_list(
            "code",
            flat=True,
        )
    )
