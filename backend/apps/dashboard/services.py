"""
-*- coding: utf-8 -*-
@File  : services.py
@Author: 61ackPink
@Time  : 2026/11/09
@Desc  : 仪表盘数据统计
"""

from django.db.models import Count, Q

from apps.rbac.models import Page, Permission, Role
from apps.users.models import User


def get_user_data():
    """统计用户数量。"""
    return User.objects.aggregate(
        total=Count("id"),
        active=Count("id", filter=Q(status=User.Status.ACTIVE)),
        pending=Count(
            "id",
            filter=Q(status=User.Status.PENDING_REVIEW),
        ),
        rejected=Count(
            "id",
            filter=Q(status=User.Status.REJECTED),
        ),
        disabled=Count(
            "id",
            filter=Q(status=User.Status.DISABLED),
        ),
    )


def get_role_data():
    """统计角色数量和未分配角色的用户数量。"""
    data = Role.objects.aggregate(
        total=Count("id"),
        active=Count("id", filter=Q(is_active=True)),
        disabled=Count("id", filter=Q(is_active=False)),
    )
    data["unassigned_users"] = User.objects.filter(
        role__isnull=True,
    ).count()

    return data


def get_page_data():
    """统计目录和普通页面数量。"""
    return Page.objects.aggregate(
        total=Count("id"),
        directories=Count(
            "id",
            filter=Q(page_type=Page.Type.DIRECTORY),
        ),
        pages=Count(
            "id",
            filter=Q(page_type=Page.Type.PAGE),
        ),
        active=Count("id", filter=Q(is_active=True)),
        disabled=Count("id", filter=Q(is_active=False)),
    )


def get_permission_data():
    """统计操作权限数量。"""
    return Permission.objects.aggregate(
        total=Count("id"),
        active=Count("id", filter=Q(is_active=True)),
        disabled=Count("id", filter=Q(is_active=False)),
        unassigned=Count(
            "id",
            filter=Q(roles__isnull=True),
            distinct=True,
        ),
    )



def get_dashboard_summary(user):
    """按照当前用户的查看权限返回仪表盘统计。"""
    if user.is_root:
        permission_codes = {
            "users.view",
            "roles.view",
            "pages.view",
            "permissions.view",
        }
    elif user.role is None or not user.role.is_active:
        permission_codes = set()
    else:
        selected_page_ids = user.role.pages.filter(
            is_active=True,
        ).values_list(
            "id",
            flat=True,
        )
        permission_codes = set(
            user.role.permissions.filter(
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

    return {
        "users": (
            get_user_data()
            if "users.view" in permission_codes
            else None
        ),
        "roles": (
            get_role_data()
            if "roles.view" in permission_codes
            else None
        ),
        "pages": (
            get_page_data()
            if "pages.view" in permission_codes
            else None
        ),
        "permissions": (
            get_permission_data()
            if "permissions.view" in permission_codes
            else None
        ),
    }
