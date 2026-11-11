"""
-*- coding: utf-8 -*-
@File  : logout_service.py
@Author: 61ackPink
@Time  : 2026/10/23
@Desc  : 用户退出登录服务
"""

import logging

from django.db import transaction
from django.db.models import F

from apps.audit.services import create_operation_log
from apps.users.models import User


logger = logging.getLogger(__name__)


@transaction.atomic
def logout_user(*, user, audit_context=None):
    """增加Token版本，使用户已经签发的Token全部失效。"""
    old_token_version = user.token_version

    User.objects.filter(
        pk=user.pk,
    ).update(
        token_version=F("token_version") + 1,
    )

    user.refresh_from_db(
        fields=[
            "token_version",
        ]
    )

    create_operation_log(
        operator=user,
        module="users",
        action="users.logout_all",
        action_name="退出全部登录状态",
        summary=(
            f"用户 {user.username} 退出了全部登录状态。"
        ),
        target_type="user",
        target_id=user.pk,
        target_name=user.username,
        changes={
            "token_version": {
                "before": old_token_version,
                "after": user.token_version,
            },
            "active_sessions": {
                "invalidated": True,
            },
        },
        audit_context=audit_context,
    )

    logger.info(
        "用户退出登录，旧Token已失效，user_id=%s",
        user.pk,
    )
