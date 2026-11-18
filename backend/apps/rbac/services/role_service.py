"""
-*- coding: utf-8 -*-
@File  : role_service.py
@Author: 61ackPink
@Time  : 2026/11/03
@Desc  : 角色业务
"""

from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError

from apps.audit.services import create_operation_log
from apps.rbac.exceptions import RoleManageError
from apps.rbac.models import Role
from common.database import is_unique_constraint_violation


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
    _save_role(role)

    create_operation_log(
        operator=operator,
        module="rbac",
        action="roles.create",
        action_name="创建角色",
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
    _save_role(role, update_fields=update_fields)

    changes = {
        field: {
            "before": old_snapshot[field],
            "after": getattr(role, field),
        }
        for field in changed_fields
    }
    create_operation_log(
        operator=operator,
        module="rbac",
        action="roles.update",
        action_name="修改角色",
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


def _save_role(role, **save_kwargs):
    """保存角色，并只转换能够确认字段来源的并发唯一冲突。"""
    try:
        # 保存点先恢复事务可用状态，随后才能查询具体冲突字段。
        with transaction.atomic():
            role.save(**save_kwargs)
    except IntegrityError as exc:
        if not is_unique_constraint_violation(exc):
            raise

        conflicts = Role.objects.exclude(pk=role.pk)
        if conflicts.filter(name__iexact=role.name).exists():
            raise RoleManageError(
                "这个角色名称已经被使用。",
                code="role_name_conflict",
            ) from exc

        if conflicts.filter(code__iexact=role.code).exists():
            raise RoleManageError(
                "这个角色编码已经被使用。",
                code="role_code_conflict",
            ) from exc

        # 无法对应到已知唯一字段时保留原异常，不能误报成重复角色。
        raise
