"""
-*- coding: utf-8 -*-
@File  : token_service.py
@Author: 61ackPink
@Time  : 2026/10/23
@Desc  : JWT Token签发与解析服务
"""

from uuid import uuid4

import jwt
from django.conf import settings
from django.utils import timezone


class TokenType:
    """JWT Token类型。"""

    ACCESS = "access"
    REFRESH = "refresh"


def _create_token(*, user, token_type, lifetime):
    """创建指定类型的JWT。"""
    if user.pk is None:
        raise ValueError("签发Token前必须先保存用户。")

    issued_at = timezone.now()

    payload = {
        # 用户id
        "user_id": user.pk,
        # access 或 refresh
        "type": token_type,
        # 用户签发时的token版本
        "ver": user.token_version,
        # Token唯一编号
        "jti": uuid4().hex,
        # 签发时间
        "iat": issued_at,
        # 过期时间
        "exp": issued_at + lifetime,
    }

    return jwt.encode(
        payload,
        settings.JWT_CONFIG["SECRET_KEY"],
        algorithm=settings.JWT_CONFIG["ALGORITHM"],
    )


def create_access_token(user):
    """为用户签发Access Token。"""
    return _create_token(
        user=user,
        token_type=TokenType.ACCESS,
        lifetime=settings.JWT_CONFIG["ACCESS_TOKEN_LIFETIME"],
    )


def create_refresh_token(user):
    """为用户签发Refresh Token。"""
    return _create_token(
        user=user,
        token_type=TokenType.REFRESH,
        lifetime=settings.JWT_CONFIG["REFRESH_TOKEN_LIFETIME"],
    )


def create_token_pair(user):
    """为用户签发Access Token和Refresh Token。"""
    return {
        "access_token": create_access_token(user),
        "refresh_token": create_refresh_token(user),
    }


def decode_token(token, *, expected_type=None):
    """
    验证并解析JWT。

    此处只验证签名、有效期、必要字段和Token类型。
    用户状态及Token版本由认证流程继续验证。
    """
    payload = jwt.decode(
        token,
        settings.JWT_CONFIG["SECRET_KEY"],
        algorithms=[
            settings.JWT_CONFIG["ALGORITHM"],
        ],
        options={
            "require": [
                "user_id",
                "type",
                "ver",
                "jti",
                "iat",
                "exp",
            ],
        },
    )

    token_type = payload["type"]

    if token_type not in {
        TokenType.ACCESS,
        TokenType.REFRESH,
    }:
        raise jwt.InvalidTokenError("不支持的Token类型。")

    if (
        expected_type is not None
        and token_type != expected_type
    ):
        raise jwt.InvalidTokenError("Token类型不正确。")

    return payload