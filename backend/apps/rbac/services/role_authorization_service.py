"""
-*- coding: utf-8 -*-
@File  : role_authorization_service.py
@Author: 61ackPink
@Time  : 2026/11/04
@Desc  : 角色授权业务
"""

import logging

from django.db import transaction
from django.db.models import Count, Q

from apps.rbac.exceptions import RoleAuthorizationError
from apps.rbac.models import Page, Permission, Role
from apps.rbac.services.page_service import build_page_tree


logger = logging.getLogger(__name__)


def get_operator_assignable_data(operator):
    """取得当前操作人可以分配的页面和操作权限。"""
    if operator.is_root:
        pages = Page.objects.all()
        permissions = Permission.objects.all()

        return pages, permissions

    role = operator.role

    if role is None or not role.is_active:
        return Page.objects.none(), Permission.objects.none()

    pages = role.pages.filter(
        is_active=True,
    )
    page_ids = pages.values_list(
        "id",
        flat=True,
    )
    permissions = role.permissions.filter(
        is_active=True,
    ).filter(
        Q(page__isnull=True)
        | Q(
            page_id__in=page_ids,
            page__is_active=True,
        )
    )

    return pages, permissions


def get_role_authorization_data(role, operator):
    """整理操作人可分配范围内的角色授权数据。"""
    pages, permissions = get_operator_assignable_data(operator)
    pages = pages.order_by(
        "sort_order",
        "id",
    )
    permissions = permissions.select_related(
        "page",
    ).annotate(
        role_count=Count("roles", distinct=True),
    ).order_by(
        "code",
        "id",
    )

    return {
        "role_id": role.pk,
        "role_name": role.name,
        "role_code": role.code,
        "page_ids": list(
            role.pages.order_by(
                "sort_order",
                "id",
            ).values_list(
                "id",
                flat=True,
            )
        ),
        "permission_ids": list(
            role.permissions.order_by(
                "code",
                "id",
            ).values_list(
                "id",
                flat=True,
            )
        ),
        "available_pages": build_page_tree(pages),
        "available_permissions": permissions,
    }


@transaction.atomic
def update_role_authorization(
    *,
    role_id,
    page_ids,
    permission_ids,
    operator,
):
    """完整替换角色的页面和操作权限。"""
    try:
        role = Role.objects.select_for_update().get(
            pk=role_id,
        )
    except Role.DoesNotExist as exc:
        raise RoleAuthorizationError(
            "角色不存在。",
            code="role_not_found",
        ) from exc

    if not operator.is_root and role.pk == operator.role_id:
        raise RoleAuthorizationError(
            "不能修改自己当前角色的权限。",
            code="cannot_change_own_role_authorization",
            status_code=403,
        )

    pages = list(
        Page.objects.select_related("parent").filter(
            pk__in=page_ids,
        )
    )

    found_page_ids = {
        page.pk
        for page in pages
    }
    missing_page_ids = sorted(
        set(page_ids) - found_page_ids
    )

    if missing_page_ids:
        raise RoleAuthorizationError(
            f"页面不存在：{missing_page_ids}。",
            code="page_not_found",
        )

    inactive_page_ids = sorted(
        page.pk
        for page in pages
        if not page.is_active
    )

    if inactive_page_ids:
        raise RoleAuthorizationError(
            f"页面已经停用：{inactive_page_ids}。",
            code="page_not_active",
        )

    # 选择子页面时自动补齐上级目录。
    all_pages = {
        page.pk: page
        for page in pages
    }

    for page in pages:
        parent = page.parent

        while parent is not None:
            if not parent.is_active:
                raise RoleAuthorizationError(
                    f"上级页面已经停用：{parent.pk}。",
                    code="parent_page_not_active",
                )

            all_pages[parent.pk] = parent
            parent = parent.parent

    if not operator.is_root:
        operator_pages, operator_permissions = (
            get_operator_assignable_data(operator)
        )
        operator_page_ids = set(
            operator_pages.values_list(
                "id",
                flat=True,
            )
        )
        unauthorized_page_ids = sorted(
            set(all_pages) - operator_page_ids
        )

        if unauthorized_page_ids:
            raise RoleAuthorizationError(
                "不能分配自己没有的页面。",
                code="page_outside_assignable_scope",
                status_code=403,
            )

    permissions = list(
        Permission.objects.select_related("page").filter(
            pk__in=permission_ids,
        )
    )

    found_permission_ids = {
        permission.pk
        for permission in permissions
    }
    missing_permission_ids = sorted(
        set(permission_ids) - found_permission_ids
    )

    if missing_permission_ids:
        raise RoleAuthorizationError(
            f"操作权限不存在：{missing_permission_ids}。",
            code="permission_not_found",
        )

    inactive_permission_ids = sorted(
        permission.pk
        for permission in permissions
        if not permission.is_active
    )

    if inactive_permission_ids:
        raise RoleAuthorizationError(
            f"操作权限已经停用：{inactive_permission_ids}。",
            code="permission_not_active",
        )

    if not operator.is_root:
        operator_permission_ids = set(
            operator_permissions.values_list(
                "id",
                flat=True,
            )
        )
        unauthorized_permission_ids = sorted(
            found_permission_ids - operator_permission_ids
        )

        if unauthorized_permission_ids:
            raise RoleAuthorizationError(
                "不能分配自己没有的操作权限。",
                code="permission_outside_assignable_scope",
                status_code=403,
            )

    all_page_ids = set(all_pages)
    missing_permission_page_ids = sorted({
        permission.page_id
        for permission in permissions
        if (
            permission.page_id is not None
            and permission.page_id not in all_page_ids
        )
    })

    if missing_permission_page_ids:
        raise RoleAuthorizationError(
            "请先给角色选择操作权限所属的页面："
            f"{missing_permission_page_ids}。",
            code="permission_page_not_selected",
        )

    role.pages.set(all_pages.values())
    role.permissions.set(permissions)

    logger.info(
        "角色授权已更新，role_id=%s，operator_id=%s，"
        "page_count=%s，permission_count=%s",
        role.pk,
        operator.pk,
        len(all_pages),
        len(permissions),
    )

    return role
