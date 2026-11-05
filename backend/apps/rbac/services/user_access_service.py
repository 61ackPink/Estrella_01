"""
-*- coding: utf-8 -*-
@File  : user_access_service.py
@Author: 61ackPink
@Time  : 2026/11/05
@Desc  : 当前用户页面和操作权限
"""

from django.db.models import Q

from apps.rbac.models import Page, Permission
from apps.rbac.services.page_service import build_page_tree


def get_user_access_data(user):
    """返回当前用户可见页面和操作权限。"""
    role = user.role

    if user.is_root:
        pages = Page.objects.filter(
            is_active=True,
            is_visible=True,
        ).order_by(
            "sort_order",
            "id",
        )

        permission_codes = list(
            Permission.objects.filter(
                is_active=True,
            ).filter(
                Q(page__isnull=True)
                | Q(page__is_active=True)
            ).order_by(
                "code",
            ).values_list(
                "code",
                flat=True,
            )
        )

    elif role is None or not role.is_active:
        pages = Page.objects.none()
        permission_codes = []

    else:
        active_pages = role.pages.filter(
            is_active=True,
        )
        pages = active_pages.filter(
            is_visible=True,
        ).order_by(
            "sort_order",
            "id",
        )

        selected_page_ids = set(
            active_pages.values_list(
                "id",
                flat=True,
            )
        )

        permission_codes = list(
            role.permissions.filter(
                is_active=True,
            ).filter(
                Q(page__isnull=True)
                | Q(
                    page_id__in=selected_page_ids,
                    page__is_active=True,
                )
            ).order_by(
                "code",
            ).values_list(
                "code",
                flat=True,
            )
        )

    return {
        "is_root": user.is_root,
        "role_id": role.pk if role else None,
        "role_name": role.name if role else None,
        "role_code": role.code if role else None,
        "role_is_active": role.is_active if role else None,
        "pages": build_page_tree(pages),
        "permission_codes": permission_codes,
    }
