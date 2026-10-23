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

from apps.users.models import User


logger = logging.getLogger(__name__)


@transaction.atomic
def logout_user(*, user):
    """增加Token版本，使用户已经签发的Token全部失效。"""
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

    logger.info(
        "用户退出登录，旧Token已失效，user_id=%s",
        user.pk,
    )