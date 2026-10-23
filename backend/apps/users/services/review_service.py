"""
-*- coding: utf-8 -*-
@File  : review_service.py
@Author: 61ackPink
@Time  : 2026/10/23
@Desc  : 用户审核
"""

import logging

from django.db import transaction

from apps.users.exceptions import UserReviewError
from apps.users.models import User


logger = logging.getLogger(__name__)


@transaction.atomic
def approve_user(*, user_id, reviewer):
    """审核通过一个注册用户。"""
    try:
        user = User.objects.select_for_update().get(
            pk=user_id,
        )
    except User.DoesNotExist as exc:
        raise UserReviewError(
            "用户不存在。",
            code="user_not_found",
        ) from exc

    if user.status != User.Status.PENDING_REVIEW:
        raise UserReviewError(
            "这个用户不在待审核状态。",
            code="user_not_pending",
        )

    user.status = User.Status.ACTIVE
    user.save(
        update_fields=[
            "status",
            "updated_at",
        ]
    )

    logger.info(
        "用户审核通过，user_id=%s，reviewer_id=%s",
        user.pk,
        reviewer.pk,
    )

    return user