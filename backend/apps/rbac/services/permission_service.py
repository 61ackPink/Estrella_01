"""
-*- coding: utf-8 -*-
@File  : permission_service.py
@Author: 61ackPink
@Time  : 2026/11/03
@Desc  : 操作权限业务
"""

from django.db import transaction
from django.db.models.deletion import ProtectedError

from apps.rbac.exceptions import PermissionManageError
from apps.rbac.models import Page, Permission


_PAGE_NOT_PROVIDED = object()


@transaction.atomic
def create_permission(
    *,
    name,
    code,
    page_id=None,
    description="",
    is_active=True,
):
    """创建操作权限。"""
    page = None

    if page_id is not None:
        try:
            page = Page.objects.get(
                pk=page_id,
            )
        except Page.DoesNotExist as exc:
            raise PermissionManageError(
                "所属页面不存在。",
                code="permission_page_not_found",
            ) from exc

        if page.page_type != Page.Type.PAGE:
            raise PermissionManageError(
                "操作权限只能关联普通页面，不能关联目录。",
                code="permission_page_must_be_page",
            )

    permission = Permission(
        name=name,
        code=code,
        page=page,
        description=description,
        is_active=is_active,
    )

    permission.full_clean()
    permission.save()

    return permission


@transaction.atomic
def update_permission(
    *,
    permission_id,
    page_id=_PAGE_NOT_PROVIDED,
    **data,
):
    """修改操作权限。"""
    try:
        permission = Permission.objects.select_for_update().get(
            pk=permission_id,
        )
    except Permission.DoesNotExist as exc:
        raise PermissionManageError(
            "操作权限不存在。",
            code="permission_not_found",
        ) from exc

    if (
        permission.is_system
        and "code" in data
        and data["code"] != permission.code
    ):
        raise PermissionManageError(
            "系统权限不能修改权限编码。",
            code="system_permission_code_protected",
        )

    page = None

    if page_id is not _PAGE_NOT_PROVIDED:
        if page_id is not None:
            try:
                page = Page.objects.get(
                    pk=page_id,
                )
            except Page.DoesNotExist as exc:
                raise PermissionManageError(
                    "所属页面不存在。",
                    code="permission_page_not_found",
                ) from exc

            if page.page_type != Page.Type.PAGE:
                raise PermissionManageError(
                    "操作权限只能关联普通页面，不能关联目录。",
                    code="permission_page_must_be_page",
                )

    update_fields = []

    for field, value in data.items():
        if getattr(permission, field) != value:
            setattr(permission, field, value)
            update_fields.append(field)

    if (
        page_id is not _PAGE_NOT_PROVIDED
        and permission.page_id != page_id
    ):
        permission.page = page
        update_fields.append("page")

    if not update_fields:
        raise PermissionManageError(
            "操作权限信息没有变化。",
            code="permission_not_changed",
        )

    permission.full_clean()
    update_fields.append("updated_at")
    permission.save(update_fields=update_fields)

    return permission


@transaction.atomic
def delete_permission(*, permission_id):
    """删除没有被角色使用的普通权限。"""
    try:
        permission = Permission.objects.select_for_update().get(
            pk=permission_id,
        )
    except Permission.DoesNotExist as exc:
        raise PermissionManageError(
            "操作权限不存在。",
            code="permission_not_found",
        ) from exc

    if permission.is_system:
        raise PermissionManageError(
            "系统权限不能删除。",
            code="system_permission_delete_protected",
        )

    if permission.role_relations.exists():
        raise PermissionManageError(
            "这个权限已经分配给角色，不能删除。",
            code="permission_in_use_by_role",
        )

    try:
        permission.delete()
    except ProtectedError as exc:
        raise PermissionManageError(
            "这个权限正在被其他数据使用，不能删除。",
            code="permission_delete_protected",
        ) from exc
