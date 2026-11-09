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


def get_dashboard_summary():
    """统计仪表盘需要展示的基础数量。"""
    user_data = User.objects.aggregate(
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
    role_data = Role.objects.aggregate(
        total=Count("id"),
        active=Count("id", filter=Q(is_active=True)),
        disabled=Count("id", filter=Q(is_active=False)),
    )
    role_data["unassigned_users"] = User.objects.filter(
        role__isnull=True,
    ).count()
    page_data = Page.objects.aggregate(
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
    permission_data = Permission.objects.aggregate(
        total=Count("id"),
        active=Count("id", filter=Q(is_active=True)),
        disabled=Count("id", filter=Q(is_active=False)),
        unassigned=Count(
            "id",
            filter=Q(roles__isnull=True),
            distinct=True,
        ),
    )

    return {
        "users": user_data,
        "roles": role_data,
        "pages": page_data,
        "permissions": permission_data,
    }
