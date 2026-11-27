"""
-*- coding: utf-8 -*-
@File  : permission_service.py
@Author: 61ackPink
@Time  : 2026/11/03
@Desc  : 操作权限业务
"""

from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError

from apps.audit.services import create_operation_log
from apps.rbac.exceptions import PermissionManageError
from apps.rbac.models import Page, Permission
from common.database import is_unique_constraint_violation


_PAGE_NOT_PROVIDED = object()


@transaction.atomic
def create_permission(
    *,
    name,
    code,
    page_id=None,
    description="",
    is_active=True,
    operator,
    audit_context=None,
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
    _save_permission(permission)

    create_operation_log(
        operator=operator,
        module="rbac",
        action="permissions.create",
        action_name="创建操作权限",
        target_type="permission",
        target_id=permission.pk,
        target_name=permission.name,
        changes={
            "permission": {
                "after": _build_permission_snapshot(permission),
            },
        },
        audit_context=audit_context,
    )

    return permission


@transaction.atomic
def update_permission(
    *,
    permission_id,
    page_id=_PAGE_NOT_PROVIDED,
    operator,
    audit_context=None,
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

    old_snapshot = _build_permission_snapshot(permission)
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
    changed_fields = list(update_fields)
    update_fields.append("updated_at")
    _save_permission(permission, update_fields=update_fields)

    new_snapshot = _build_permission_snapshot(permission)
    changes = {
        field: {
            "before": old_snapshot[field],
            "after": new_snapshot[field],
        }
        for field in changed_fields
    }

    create_operation_log(
        operator=operator,
        module="rbac",
        action="permissions.update",
        action_name="修改操作权限",
        target_type="permission",
        target_id=permission.pk,
        target_name=permission.name,
        changes=changes,
        audit_context=audit_context,
    )

    return permission


@transaction.atomic
def delete_permission(
    *,
    permission_id,
    operator,
    audit_context=None,
):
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

    permission_id_snapshot = permission.pk
    permission_snapshot = _build_permission_snapshot(permission)

    try:
        permission.delete()
    except ProtectedError as exc:
        raise PermissionManageError(
            "这个权限正在被其他数据使用，不能删除。",
            code="permission_delete_protected",
        ) from exc

    create_operation_log(
        operator=operator,
        module="rbac",
        action="permissions.delete",
        action_name="删除操作权限",
        target_type="permission",
        target_id=permission_id_snapshot,
        target_name=permission_snapshot["name"],
        changes={
            "permission": {
                "before": permission_snapshot,
            },
        },
        audit_context=audit_context,
    )


def _build_permission_snapshot(permission):
    """整理操作日志中的权限快照。"""
    page = permission.page

    return {
        "name": permission.name,
        "code": permission.code,
        "page": (
            {
                "id": page.pk,
                "code": page.code,
                "name": page.name,
            }
            if page
            else None
        ),
        "description": permission.description,
        "is_system": permission.is_system,
        "is_active": permission.is_active,
    }


def _save_permission(permission, **save_kwargs):
    """保存权限，并转换能够确认来源的编码唯一冲突。"""
    try:
        with transaction.atomic():
            permission.save(**save_kwargs)
    except IntegrityError as exc:
        if not is_unique_constraint_violation(exc):
            raise

        if Permission.objects.exclude(pk=permission.pk).filter(
            code__iexact=permission.code,
        ).exists():
            raise PermissionManageError(
                "这个权限编码已经被使用。",
                code="permission_code_conflict",
            ) from exc

        raise
