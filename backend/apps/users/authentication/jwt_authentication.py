"""
-*- coding: utf-8 -*-
@File  : jwt_authentication.py
@Author: 61ackPink
@Time  : 2026/10/23
@Desc  : JWT请求认证
"""

import jwt
from rest_framework.authentication import (
    BaseAuthentication,
    get_authorization_header,
)
from rest_framework.exceptions import AuthenticationFailed

from apps.users.models import User
from apps.users.services import TokenType, decode_token


class JWTAuthentication(BaseAuthentication):
    """使用Access Token识别当前请求用户。"""

    keyword = "Bearer"

    def authenticate(self, request):
        """验证Authorization请求头中的Access Token。"""
        authorization = get_authorization_header(request).split()

        if not authorization:
            return None

        if authorization[0].decode("utf-8").lower() != self.keyword.lower():
            return None

        if len(authorization) != 2:
            raise AuthenticationFailed(
                "Authorization请求头格式不正确。"
            )

        token = authorization[1].decode("utf-8")

        try:
            payload = decode_token(
                token,
                expected_type=TokenType.ACCESS,
            )
        except jwt.ExpiredSignatureError as exc:
            raise AuthenticationFailed(
                "Access Token已过期。"
            ) from exc
        except jwt.InvalidTokenError as exc:
            raise AuthenticationFailed(
                "Access Token无效。"
            ) from exc

        try:
            user = User.objects.select_related("role").get(
                pk=payload["user_id"],
            )
        except User.DoesNotExist as exc:
            raise AuthenticationFailed(
                "Access Token对应的用户不存在。"
            ) from exc

        if not user.can_login():
            raise AuthenticationFailed(
                "当前账号状态不允许访问系统。"
            )

        if payload["ver"] != user.token_version:
            raise AuthenticationFailed(
                "Access Token已失效，请重新登录。"
            )

        return user, payload

    def authenticate_header(self, request):
        """返回认证类型，使认证失败响应使用401状态码。"""
        return self.keyword