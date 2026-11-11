"""
-*- coding: utf-8 -*-
@File  : review_service.py
@Author: 61ackPink
@Time  : 2026/10/23
@Desc  : 用户审核
"""

import logging

from django.db import transaction
from django.utils import timezone

from apps.audit.services import create_operation_log
from apps.users.exceptions import UserReviewError
from apps.users.models import User


logger = logging.getLogger(__name__)


@transaction.atomic
def review_user(
    *,
    user_id,
    reviewer,
    result,
    reason="",
    audit_context=None,
):
    """保存用户审核结果。"""
    try:
        user = User.objects.select_for_update().get(pk=user_id)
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

    status_map = {
        "approved": User.Status.ACTIVE,
        "rejected": User.Status.REJECTED,
    }

    if result not in status_map:
        raise UserReviewError(
            "审核结果不正确。",
            code="invalid_review_result",
        )

    old_status = user.status

    user.status = status_map[result]
    user.reviewed_at = timezone.now()
    user.reviewed_by = reviewer
    user.review_reason = reason.strip()
    user.save(
        update_fields=[
            "status",
            "reviewed_at",
            "reviewed_by",
            "review_reason",
            "updated_at",
        ]
    )

    # 操作日志记录
    result_name = (
        "审核通过"
        if result == "approved"
        else "审核拒绝"
    )

    changes = {
        "status": {
            "before": old_status,
            "after": user.status,
        },
        "review_result": {
            "after": result,
        },
    }

    if user.review_reason:
        changes["review_reason"] = {
            "after": user.review_reason,
        }

    create_operation_log(
        operator=reviewer,
        module="users",
        action="users.review",
        action_name="审核用户",
        summary=(
            f"{result_name}用户 {user.username} 的注册申请。"
        ),
        target_type="user",
        target_id=user.pk,
        target_name=user.username,
        changes=changes,
        audit_context=audit_context,
    )

    # 控制台日志
    logger.info(
        "用户审核完成，user_id=%s，reviewer_id=%s，result=%s",
        user.pk,
        reviewer.pk,
        result,
    )

    return user
