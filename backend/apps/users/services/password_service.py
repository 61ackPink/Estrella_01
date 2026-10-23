"""
-*- coding: utf-8 -*-
@File  : password_service.py
@Author: 61ackPink
@Time  : 2026/10/23
@Desc  : 用户密码服务
"""

import logging

from django.db import transaction

from apps.users.exceptions import PasswordChangeError
from apps.users.models import User


logger = logging.getLogger(__name__)


@transaction.atomic
def change_password(*, user, old_password, new_password):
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

    logger.info(
        "用户修改密码成功，旧Token已失效，user_id=%s",
        locked_user.pk,
    )