"""
-*- coding: utf-8 -*-
@File  : token_refresh_service.py
@Author: 61ackPink
@Time  : 2026/10/23
@Desc  : JWT Token刷新服务
"""

import jwt

from apps.users.exceptions import UserLoginError
from apps.users.models import User
from apps.users.services.token_service import (
    TokenType,
    create_access_token,
    decode_token,
)


def refresh_access_token(*, refresh_token):
    """验证Refresh Token并签发新的Access Token。"""
    try:
        payload = decode_token(
            refresh_token,
            expected_type=TokenType.REFRESH,
        )
    except jwt.ExpiredSignatureError as exc:
        raise UserLoginError(
            "Refresh Token已过期，请重新登录。",
            code="refresh_token_expired",
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise UserLoginError(
            "Refresh Token无效。",
            code="invalid_refresh_token",
        ) from exc

    try:
        user = User.objects.get(
            pk=payload["user_id"],
        )
    except User.DoesNotExist as exc:
        raise UserLoginError(
            "Refresh Token对应的用户不存在。",
            code="invalid_refresh_token",
        ) from exc

    if not user.can_login():
        raise UserLoginError(
            "当前账号状态不允许刷新Token。",
            code="account_unavailable",
        )

    if payload["ver"] != user.token_version:
        raise UserLoginError(
            "Refresh Token已失效，请重新登录。",
            code="refresh_token_revoked",
        )

    return {
        "access_token": create_access_token(user),
    }