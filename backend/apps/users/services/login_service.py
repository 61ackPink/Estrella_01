"""
-*- coding: utf-8 -*-
@File  : login_service.py
@Author: 61ackPink
@Time  : 2026/10/23
@Desc  : 用户登录服务
"""

import logging

from django.contrib.auth.hashers import check_password, make_password
from django.db import transaction
from django.utils import timezone

from apps.users.exceptions import UserLoginError
from apps.users.models import User
from apps.users.services.token_service import create_token_pair


logger = logging.getLogger(__name__)

# 用户不存在时仍然执行一次密码哈希校验，
# 减少通过响应时间判断用户名是否存在的风险。
DUMMY_PASSWORD_HASH = make_password(
    "EstrellaDummyPasswordForLoginCheck",
)


def _raise_status_error(user):
    """根据用户状态抛出对应的登录异常。"""
    status_messages = {
        User.Status.PENDING_REVIEW: "账号正在等待审核。",
        User.Status.PENDING_ACTIVATION: "账号尚未激活。",
        User.Status.DISABLED: "账号已被停用。",
    }

    raise UserLoginError(
        status_messages.get(
            user.status,
            "当前账号状态不允许登录。",
        ),
        code="account_unavailable",
    )


@transaction.atomic
def login_user(*, username, password):
    """验证用户身份并签发Token。"""
    username = username.strip()

    try:
        user = User.objects.select_related("role").get(
            username=username,
        )
    except User.DoesNotExist as exc:
        check_password(
            password,
            DUMMY_PASSWORD_HASH,
        )

        raise UserLoginError(
            "用户名或密码错误。",
            code="invalid_credentials",
        ) from exc

    if not user.check_password(password):
        raise UserLoginError(
            "用户名或密码错误。",
            code="invalid_credentials",
        )

    if not user.can_login():
        _raise_status_error(user)

    login_time = timezone.now()

    User.objects.filter(pk=user.pk).update(
        last_login=login_time,
    )
    user.last_login = login_time

    tokens = create_token_pair(user)

    logger.info(
        "用户登录成功，user_id=%s",
        user.pk,
    )

    return {
        "user": user,
        "access_token": tokens["access_token"],
        "refresh_token": tokens["refresh_token"],
    }