"""
-*- coding: utf-8 -*-
@File  : role_service.py
@Author: 61ackPink
@Time  : 2026/11/03
@Desc  : 角色业务
"""

from django.db import transaction
from django.db.models.deletion import ProtectedError

from apps.rbac.exceptions import RoleManageError
from apps.rbac.models import Role


@transaction.atomic
def create_role(
    *,
    name,
    code,
    description="",
    is_active=True,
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

    return role


@transaction.atomic
def update_role(*, role_id, **data):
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
    update_fields.append("updated_at")
    role.save(update_fields=update_fields)

    return role


@transaction.atomic
def delete_role(*, role_id):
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

    try:
        role.delete()
    except ProtectedError as exc:
        raise RoleManageError(
            "这个角色正在被其他数据使用，不能删除。",
            code="role_delete_protected",
        ) from exc
