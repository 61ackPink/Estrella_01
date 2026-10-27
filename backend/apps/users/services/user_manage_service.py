"""
-*- coding: utf-8 -*-
@File  : user_manage_service.py
@Author: 61ackPink
@Time  : 2026/10/26
@Desc  : 修改用户状态
"""

import logging

from django.db import transaction

from apps.users.exceptions import UserManageError
from apps.users.models import User


logger = logging.getLogger(__name__)


@transaction.atomic
def update_user_status(*, user_id, new_status, operator):
    """停用或恢复一个用户。"""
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
            "不能修改根管理员的状态。",
            code="root_user_protected",
        )

    allowed_current_statuses = {
        User.Status.ACTIVE,
        User.Status.DISABLED,
    }

    if user.status not in allowed_current_statuses:
        raise UserManageError(
            "这个用户当前不能修改状态。",
            code="status_change_not_allowed",
        )

    if user.status == new_status:
        raise UserManageError(
            "用户已经是这个状态。",
            code="status_not_changed",
        )

    user.status = new_status

    update_fields = [
        "status",
        "updated_at",
    ]

    if new_status == User.Status.DISABLED:
        user.invalidate_tokens()
        update_fields.append("token_version")

    user.save(
        update_fields=update_fields,
    )

    logger.info(
        "用户状态已修改，user_id=%s，operator_id=%s，status=%s",
        user.pk,
        operator.pk,
        new_status,
    )

    return user