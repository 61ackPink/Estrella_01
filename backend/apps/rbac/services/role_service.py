"""
-*- coding: utf-8 -*-
@File  : role_service.py
@Author: 61ackPink
@Time  : 2026/11/03
@Desc  : 角色业务
"""

from django.db import transaction
from django.db.models.deletion import ProtectedError

from apps.audit.services import create_operation_log
from apps.rbac.exceptions import RoleManageError
from apps.rbac.models import Role


@transaction.atomic
def create_role(
    *,
    name,
    code,
    description="",
    is_active=True,
    operator,
    audit_context=None,
):
    """创建角色。"""
    role = Role(
        name=name,
        code=code,
        description=description,
        is_active=is_active,
    )

    role.full_clean()
    role.save()

    create_operation_log(
        operator=operator,
        module="rbac",
        action="roles.create",
        action_name="创建角色",
        summary=f"创建角色 {role.name}。",
        target_type="role",
        target_id=role.pk,
        target_name=role.name,
        changes={
            "role": {
                "after": _build_role_snapshot(role),
            },
        },
        audit_context=audit_context,
    )

    return role


@transaction.atomic
def update_role(
    *,
    role_id,
    operator,
    audit_context=None,
    **data,
):
    """修改角色。"""
    try:
        role = Role.objects.select_for_update().get(
            pk=role_id,
        )
    except Role.DoesNotExist as exc:
        raise RoleManageError(
            "角色不存在。",
            code="role_not_found",
        ) from exc

    if (
        role.is_system
        and "code" in data
        and data["code"] != role.code
    ):
        raise RoleManageError(
            "系统角色不能修改角色编码。",
            code="system_role_code_protected",
        )

    old_snapshot = _build_role_snapshot(role)
    update_fields = []

    for field, value in data.items():
        if getattr(role, field) != value:
            setattr(role, field, value)
            update_fields.append(field)

    if not update_fields:
        raise RoleManageError(
            "角色信息没有变化。",
            code="role_not_changed",
        )

    role.full_clean()
    changed_fields = list(update_fields)
    update_fields.append("updated_at")
    role.save(update_fields=update_fields)

    changes = {
        field: {
            "before": old_snapshot[field],
            "after": getattr(role, field),
        }
        for field in changed_fields
    }
    old_name = old_snapshot["name"]

    create_operation_log(
        operator=operator,
        module="rbac",
        action="roles.update",
        action_name="修改角色",
        summary=f"修改角色 {old_name}。",
        target_type="role",
        target_id=role.pk,
        target_name=role.name,
        changes=changes,
        audit_context=audit_context,
    )

    return role


@transaction.atomic
def delete_role(
    *,
    role_id,
    operator,
    audit_context=None,
):
    """删除没有用户使用的普通角色。"""
    try:
        role = Role.objects.select_for_update().get(
            pk=role_id,
        )
    except Role.DoesNotExist as exc:
        raise RoleManageError(
            "角色不存在。",
            code="role_not_found",
        ) from exc

    if role.is_system:
        raise RoleManageError(
            "系统角色不能删除。",
            code="system_role_delete_protected",
        )

    if role.users.exists():
        raise RoleManageError(
            "这个角色正在被用户使用，不能删除。",
            code="role_in_use",
        )

    role_id_snapshot = role.pk
    role_snapshot = _build_role_snapshot(role)

    try:
        role.delete()
    except ProtectedError as exc:
        raise RoleManageError(
            "这个角色正在被其他数据使用，不能删除。",
            code="role_delete_protected",
        ) from exc

    create_operation_log(
        operator=operator,
        module="rbac",
        action="roles.delete",
        action_name="删除角色",
        summary=f"删除角色 {role_snapshot['name']}。",
        target_type="role",
        target_id=role_id_snapshot,
        target_name=role_snapshot["name"],
        changes={
            "role": {
                "before": role_snapshot,
            },
        },
        audit_context=audit_context,
    )


def _build_role_snapshot(role):
    """整理操作日志中的角色快照。"""
    return {
        "name": role.name,
        "code": role.code,
        "description": role.description,
        "is_system": role.is_system,
        "is_active": role.is_active,
    }
