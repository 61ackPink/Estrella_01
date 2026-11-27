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

PRODUCT_VIEW_PERMISSIONS = {
    "products.view",
    "products_taxonomy.view",
    "assets.view",
}


def get_dashboard_permission_codes(user, available_codes=SYSTEM_VIEW_PERMISSIONS):
    """返回当前用户有效的仪表盘查看权限。"""
    if user.is_root:
        return available_codes.copy()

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
            code__in=available_codes,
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
