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
from apps.dashboard.permissions import get_dashboard_permission_codes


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


def get_role_data(*, include_unassigned_users=False):
    """统计角色数量。"""
    data = Role.objects.aggregate(
        total=Count("id"),
        active=Count("id", filter=Q(is_active=True)),
        disabled=Count("id", filter=Q(is_active=False)),
    )
    if include_unassigned_users:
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


def get_permission_data(*, include_unassigned=False):
    """统计操作权限数量。"""
    fields = {
        "total": Count("id"),
        "active": Count("id", filter=Q(is_active=True)),
        "disabled": Count("id", filter=Q(is_active=False)),
    }

    if include_unassigned:
        fields["unassigned"] = Count(
            "id",
            filter=Q(roles__isnull=True),
            distinct=True,
        )

    return Permission.objects.aggregate(
        **fields,
    )


def get_system_overview(permission_codes):
    """返回综合总览中的系统摘要。"""
    if not permission_codes:
        return None

    data = {
        "user_total": None,
        "pending_user_count": None,
        "role_total": None,
        "page_total": None,
        "permission_total": None,
    }

    if "users.view" in permission_codes:
        user_data = User.objects.aggregate(
            user_total=Count("id"),
            pending_user_count=Count(
                "id",
                filter=Q(status=User.Status.PENDING_REVIEW),
            ),
        )
        data.update(user_data)

    if "roles.view" in permission_codes:
        data["role_total"] = Role.objects.count()

    if "pages.view" in permission_codes:
        data["page_total"] = Page.objects.count()

    if "permissions.view" in permission_codes:
        data["permission_total"] = Permission.objects.count()

    return data


def get_dashboard_overview(user):
    """返回当前已开发业务模块的综合摘要。"""
    permission_codes = get_dashboard_permission_codes(user)

    return {
        "system": get_system_overview(permission_codes),
        "products": None,
        "inventory": None,
        "orders": None,
        "finance": None,
    }


def get_system_dashboard(user):
    """按照查看权限返回完整的系统管理统计。"""
    permission_codes = get_dashboard_permission_codes(user)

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


def get_dashboard_summary(user):
    """保留旧仪表盘接口的返回结构。"""
    permission_codes = get_dashboard_permission_codes(user)

    return {
        "users": (
            get_user_data()
            if "users.view" in permission_codes
            else None
        ),
        "roles": (
            get_role_data(include_unassigned_users=True)
            if "roles.view" in permission_codes
            else None
        ),
        "pages": (
            get_page_data()
            if "pages.view" in permission_codes
            else None
        ),
        "permissions": (
            get_permission_data(include_unassigned=True)
            if "permissions.view" in permission_codes
            else None
        ),
    }
