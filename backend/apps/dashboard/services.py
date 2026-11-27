"""
-*- coding: utf-8 -*-
@File  : services.py
@Author: 61ackPink
@Time  : 2026/11/09
@Desc  : 仪表盘数据统计
"""

from django.db.models import Count, Q

from apps.assets.models import ImageAsset
from apps.products.models import Product, ProductCategory, ProductTag
from apps.rbac.models import Page, Permission, Role
from apps.users.models import User
from apps.dashboard.permissions import (
    PRODUCT_VIEW_PERMISSIONS,
    get_dashboard_permission_codes,
)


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
    """统计角色数量。"""
    return Role.objects.aggregate(
        total=Count("id"),
        active=Count("id", filter=Q(is_active=True)),
        disabled=Count("id", filter=Q(is_active=False)),
    )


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
    )


def get_product_data():
    """一次查询统计商品主档总数及各状态数量。"""
    return Product.objects.aggregate(
        total=Count("id"),
        draft=Count("id", filter=Q(status=Product.Status.DRAFT)),
        active=Count("id", filter=Q(status=Product.Status.ACTIVE)),
        disabled=Count("id", filter=Q(status=Product.Status.DISABLED)),
    )


def get_product_dashboard(user):
    """按商品主档、分类与标签、图片资源的页面权限分别返回统计。"""
    codes = get_dashboard_permission_codes(user, PRODUCT_VIEW_PERMISSIONS)
    data = {"products": None, "categories": None, "tags": None, "images": None}

    if "products.view" in codes:
        data["products"] = get_product_data()

    if "products_taxonomy.view" in codes:
        for key, model in (("categories", ProductCategory), ("tags", ProductTag)):
            data[key] = model.objects.aggregate(
                total=Count("id"),
                active=Count("id", filter=Q(is_active=True)),
                disabled=Count("id", filter=Q(is_active=False)),
            )

    if "assets.view" in codes:
        data["images"] = ImageAsset.objects.aggregate(
            total=Count("id"),
            jpeg=Count("id", filter=Q(image_format=ImageAsset.Format.JPEG)),
            png=Count("id", filter=Q(image_format=ImageAsset.Format.PNG)),
            webp=Count("id", filter=Q(image_format=ImageAsset.Format.WEBP)),
        )

    return data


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
        "products": get_product_dashboard(user),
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
