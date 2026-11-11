"""
-*- coding: utf-8 -*-
@File  : password_service.py
@Author: 61ackPink
@Time  : 2026/10/23
@Desc  : 用户密码服务
"""

import logging

from django.db import transaction

from apps.audit.services import create_operation_log
from apps.users.exceptions import PasswordChangeError
from apps.users.models import User


logger = logging.getLogger(__name__)


@transaction.atomic
def change_password(
    *,
    user,
    old_password,
    new_password,
    audit_context=None,
):
    """验证旧密码并设置新密码。"""
    locked_user = User.objects.select_for_update().get(
        pk=user.pk,
    )

    if not locked_user.check_password(old_password):
        raise PasswordChangeError(
            "当前密码错误。",
            code="invalid_old_password",
        )

    if locked_user.check_password(new_password):
        raise PasswordChangeError(
            "新密码不能与当前密码相同。",
            code="password_unchanged",
        )

    old_token_version = locked_user.token_version
    locked_user.set_password(new_password)
    locked_user.invalidate_tokens()
    locked_user.save(
        update_fields=[
            "password",
            "password_changed_at",
            "token_version",
            "updated_at",
        ]
    )

    create_operation_log(
        operator=locked_user,
        module="users",
        action="users.password_change",
        action_name="修改密码",
        summary=(
            f"用户 {locked_user.username} 修改了登录密码，"
            "旧登录状态已失效。"
        ),
        target_type="user",
        target_id=locked_user.pk,
        target_name=locked_user.username,
        changes={
            "token_version": {
                "before": old_token_version,
                "after": locked_user.token_version,
            },
            "active_sessions": {
                "invalidated": True,
            },
        },
        audit_context=audit_context,
    )

    logger.info(
        "用户修改密码成功，旧Token已失效，user_id=%s",
        locked_user.pk,
    )
