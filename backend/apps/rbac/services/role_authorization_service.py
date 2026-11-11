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

from apps.audit.services import create_operation_log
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

    role_pages = list(role.pages.select_related("parent").filter(
        is_active=True,
    ))
    role_page_ids = {
        page.pk
        for page in role_pages
    }
    view_page_ids = set(
        role.permissions.filter(
            is_active=True,
            code__endswith=".view",
            page__page_type=Page.Type.PAGE,
            page__is_active=True,
        ).values_list(
            "page_id",
            flat=True,
        )
    )
    assignable_page_ids = set()

    for page in role_pages:
        if (
            page.page_type != Page.Type.PAGE
            or page.pk not in view_page_ids
        ):
            continue

        assignable_page_ids.add(page.pk)
        parent = page.parent

        while parent is not None:
            if (
                parent.pk not in role_page_ids
                or not parent.is_active
            ):
                break

            assignable_page_ids.add(parent.pk)
            parent = parent.parent

    pages = Page.objects.filter(
        pk__in=assignable_page_ids,
    )
    permissions = role.permissions.filter(
        is_active=True,
    ).filter(
        Q(page__isnull=True)
        | Q(
            page_id__in=assignable_page_ids,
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
    audit_context=None,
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

    old_pages = {
        page.pk: page
        for page in role.pages.all()
    }
    old_permissions = {
        permission.pk: permission
        for permission in role.permissions.all()
    }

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

    required_view_page_ids = {
        page.pk
        for page in all_pages.values()
        if page.page_type == Page.Type.PAGE
    }
    selected_view_page_ids = {
        permission.page_id
        for permission in permissions
        if (
            permission.page_id is not None
            and permission.code.endswith(".view")
        )
    }
    missing_view_page_ids = sorted(
        required_view_page_ids - selected_view_page_ids
    )

    if missing_view_page_ids:
        raise RoleAuthorizationError(
            "请先选择页面的查看权限："
            f"{missing_view_page_ids}。",
            code="page_view_permission_required",
        )

    role.pages.set(all_pages.values())
    role.permissions.set(permissions)

    new_permissions = {
        permission.pk: permission
        for permission in permissions
    }
    added_page_ids = set(all_pages) - set(old_pages)
    removed_page_ids = set(old_pages) - set(all_pages)
    added_permission_ids = set(new_permissions) - set(old_permissions)
    removed_permission_ids = set(old_permissions) - set(new_permissions)

    changes = {
        "pages": {
            "added": _build_page_audit_items(
                all_pages,
                added_page_ids,
            ),
            "removed": _build_page_audit_items(
                old_pages,
                removed_page_ids,
            ),
        },
        "permissions": {
            "added": _build_permission_audit_items(
                new_permissions,
                added_permission_ids,
            ),
            "removed": _build_permission_audit_items(
                old_permissions,
                removed_permission_ids,
            ),
        },
    }

    if any(
        group[change_type]
        for group in changes.values()
        for change_type in ["added", "removed"]
    ):
        create_operation_log(
            operator=operator,
            module="rbac",
            action="roles.authorize",
            action_name="配置角色授权",
            summary=f"更新角色 {role.name} 的页面和操作权限。",
            target_type="role",
            target_id=role.pk,
            target_name=role.name,
            changes=changes,
            audit_context=audit_context,
        )

    logger.info(
        "角色授权已更新，role_id=%s，operator_id=%s，"
        "page_count=%s，permission_count=%s",
        role.pk,
        operator.pk,
        len(all_pages),
        len(permissions),
    )

    return role


def _build_page_audit_items(pages, page_ids):
    """整理授权日志中的页面快照。"""
    return [
        {
            "id": pages[page_id].pk,
            "code": pages[page_id].code,
            "name": pages[page_id].name,
        }
        for page_id in sorted(
            page_ids,
            key=lambda item: pages[item].code,
        )
    ]


def _build_permission_audit_items(permissions, permission_ids):
    """整理授权日志中的操作权限快照。"""
    return [
        {
            "id": permissions[permission_id].pk,
            "code": permissions[permission_id].code,
            "name": permissions[permission_id].name,
        }
        for permission_id in sorted(
            permission_ids,
            key=lambda item: permissions[item].code,
        )
    ]
