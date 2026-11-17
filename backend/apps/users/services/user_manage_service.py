"""
-*- coding: utf-8 -*-
@File  : user_manage_service.py
@Author: 61ackPink
@Time  : 2026/10/27
@Desc  : 修改用户状态和角色
"""

import logging

from django.db import transaction

from apps.audit.services import create_operation_log
from apps.rbac.models import Role
from apps.users.exceptions import UserManageError
from apps.users.models import User
from common.storage import delete_storage_object_safely


logger = logging.getLogger(__name__)

# 用来区分“没有提交role_id”和“提交role_id为null”。
_ROLE_NOT_PROVIDED = object()


@transaction.atomic
def update_managed_user(
    *,
    user_id,
    operator,
    status=None,
    role_id=_ROLE_NOT_PROVIDED,
    audit_context=None,
):
    """修改用户状态或角色。"""
    try:
        user = User.objects.select_for_update().get(
            pk=user_id,
        )
    except User.DoesNotExist as exc:
        raise UserManageError(
            "用户不存在。",
            code="user_not_found",
        ) from exc

    if user.is_root:
        raise UserManageError(
            "不能修改根管理员。",
            code="root_user_protected",
        )

    allowed_current_statuses = {
        User.Status.ACTIVE,
        User.Status.DISABLED,
    }

    if user.status not in allowed_current_statuses:
        raise UserManageError(
            "这个用户当前不能修改。",
            code="user_change_not_allowed",
        )

    old_status = user.status
    old_role = user.role
    update_fields = []

    if status is not None and status != user.status:
        user.status = status
        update_fields.append("status")

        if status == User.Status.DISABLED:
            user.invalidate_tokens()
            update_fields.append("token_version")

    if role_id is not _ROLE_NOT_PROVIDED:
        if role_id is None:
            if user.role_id is not None:
                user.role = None
                update_fields.append("role")
        else:
            try:
                role = Role.objects.get(
                    pk=role_id,
                )
            except Role.DoesNotExist as exc:
                raise UserManageError(
                    "角色不存在。",
                    code="role_not_found",
                ) from exc

            if not role.can_assign():
                raise UserManageError(
                    "这个角色已经停用，不能分配。",
                    code="role_not_active",
                )

            if user.role_id != role.pk:
                user.role = role
                update_fields.append("role")

    if not update_fields:
        raise UserManageError(
            "用户信息没有变化。",
            code="user_not_changed",
        )

    update_fields.append("updated_at")

    user.save(
        update_fields=update_fields,
    )

    changes = {}
    changed_names = []

    if "status" in update_fields:
        changes["status"] = {
            "before": old_status,
            "after": user.status,
        }
        changed_names.append("账号状态")

    if "role" in update_fields:
        changes["role"] = {
            "before": _build_role_snapshot(old_role),
            "after": _build_role_snapshot(user.role),
        }
        changed_names.append("角色")

    create_operation_log(
        operator=operator,
        module="users",
        action="users.update",
        action_name="修改用户",
        summary=(
            f"修改用户 {user.username} 的"
            f"{'和'.join(changed_names)}。"
        ),
        target_type="user",
        target_id=user.pk,
        target_name=user.username,
        changes=changes,
        audit_context=audit_context,
    )

    logger.info(
        "用户信息已修改，user_id=%s，operator_id=%s，"
        "status=%s，role_id=%s",
        user.pk,
        operator.pk,
        user.status,
        user.role_id,
    )

    return user


def _build_role_snapshot(role):
    """整理操作日志中的角色快照。"""
    if role is None:
        return None

    return {
        "id": role.pk,
        "name": role.name,
        "code": role.code,
    }


@transaction.atomic
def delete_managed_user(
    *,
    user_id,
    operator,
    audit_context=None,
):
    """删除待审核或审核拒绝的用户。"""
    try:
        user = User.objects.select_for_update().get(
            pk=user_id,
        )
    except User.DoesNotExist as exc:
        raise UserManageError(
            "用户不存在。",
            code="user_not_found",
        ) from exc

    if user.is_root:
        raise UserManageError(
            "不能删除根管理员。",
            code="root_user_protected",
        )

    deletable_statuses = {
        User.Status.PENDING_REVIEW,
        User.Status.REJECTED,
    }

    if user.status not in deletable_statuses:
        raise UserManageError(
            "只能删除待审核或审核拒绝的用户。",
            code="user_delete_not_allowed",
        )

    deleted_user_id = user.pk
    deleted_username = user.username
    deleted_user_snapshot = {
        "username": user.username,
        "nickname": user.nickname,
        "status": user.status,
        "role": _build_role_snapshot(user.role),
    }
    avatar_name = user.avatar.name if user.avatar else ""
    avatar_storage = user.avatar.storage if user.avatar else None

    user.delete()

    create_operation_log(
        operator=operator,
        module="users",
        action="users.delete",
        action_name="删除用户",
        summary=f"删除用户 {deleted_username}。",
        target_type="user",
        target_id=deleted_user_id,
        target_name=deleted_username,
        changes={
            "user": {
                "before": deleted_user_snapshot,
            },
        },
        audit_context=audit_context,
    )

    if avatar_name and avatar_storage:
        transaction.on_commit(
            lambda: delete_storage_object_safely(
                avatar_storage,
                avatar_name,
            )
        )

    logger.info(
        "用户已删除，user_id=%s，operator_id=%s",
        deleted_user_id,
        operator.pk,
    )
