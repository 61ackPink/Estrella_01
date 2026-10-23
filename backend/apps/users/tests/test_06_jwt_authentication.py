"""
-*- coding: utf-8 -*-
@File  : test_06_jwt_authentication.py
@Author: 61ackPink
@Time  : 2026/10/23
@Desc  : JWT请求认证测试
"""

from datetime import timedelta

from django.test import TestCase, override_settings
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.test import APIRequestFactory

from apps.users.authentication import JWTAuthentication
from apps.users.models import User
from apps.users.services import (
    TokenType,
    create_access_token,
    create_refresh_token,
)


TEST_JWT_CONFIG = {
    "SECRET_KEY": (
        "test-jwt-secret-key-for-hs256-at-least-32-bytes"
    ),
    "ALGORITHM": "HS256",
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=30),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
}


@override_settings(JWT_CONFIG=TEST_JWT_CONFIG)
class JWTAuthenticationTests(TestCase):
    """JWT请求认证测试。"""

    def setUp(self):
        """准备认证器和请求工厂。"""
        self.authentication = JWTAuthentication()
        self.factory = APIRequestFactory()

        self.user = User(
            username="AuthUser",
            nickname="认证测试用户",
            status=User.Status.ACTIVE,
        )
        self.user.set_password("SecurePassword123!")
        self.user.save()

    def create_request(self, authorization=None):
        """创建带Authorization请求头的请求。"""
        headers = {}

        if authorization is not None:
            headers["HTTP_AUTHORIZATION"] = authorization

        return self.factory.get(
            "/api/test/",
            **headers,
        )

    def test_request_without_bearer_token_is_ignored(self):
        """没有Bearer Token时应交给后续权限类处理。"""
        no_header_request = self.create_request()
        other_scheme_request = self.create_request(
            "Basic test-credentials"
        )

        self.assertIsNone(
            self.authentication.authenticate(no_header_request)
        )
        self.assertIsNone(
            self.authentication.authenticate(other_scheme_request)
        )

    def test_invalid_authorization_format_is_rejected(self):
        """Bearer请求头格式错误时应拒绝认证。"""
        request = self.create_request(
            "Bearer token extra-content"
        )

        with self.assertRaises(AuthenticationFailed):
            self.authentication.authenticate(request)

    def test_valid_access_token_authenticates_user(self):
        """有效Access Token应返回用户和Token载荷。"""
        token = create_access_token(self.user)
        request = self.create_request(f"Bearer {token}")

        authenticated_user, payload = (
            self.authentication.authenticate(request)
        )

        self.assertEqual(authenticated_user.pk, self.user.pk)
        self.assertEqual(payload["user_id"], self.user.pk)
        self.assertEqual(payload["type"], TokenType.ACCESS)

    def test_invalid_or_refresh_token_is_rejected(self):
        """无效Token和Refresh Token不能用于接口认证。"""
        refresh_token = create_refresh_token(self.user)

        invalid_requests = [
            self.create_request("Bearer invalid-token"),
            self.create_request(f"Bearer {refresh_token}"),
        ]

        for request in invalid_requests:
            with self.subTest(
                authorization=request.META.get(
                    "HTTP_AUTHORIZATION"
                )
            ):
                with self.assertRaises(AuthenticationFailed):
                    self.authentication.authenticate(request)

    def test_missing_or_disabled_user_is_rejected(self):
        """用户不存在或已停用时应拒绝认证。"""
        missing_user_token = create_access_token(self.user)
        self.user.delete()

        with self.assertRaises(AuthenticationFailed):
            self.authentication.authenticate(
                self.create_request(
                    f"Bearer {missing_user_token}"
                )
            )

        disabled_user = User(
            username="DisabledAuthUser",
            nickname="停用认证用户",
            status=User.Status.ACTIVE,
        )
        disabled_user.set_password("SecurePassword123!")
        disabled_user.save()

        disabled_token = create_access_token(disabled_user)

        disabled_user.status = User.Status.DISABLED
        disabled_user.save(update_fields=["status"])

        with self.assertRaises(AuthenticationFailed):
            self.authentication.authenticate(
                self.create_request(
                    f"Bearer {disabled_token}"
                )
            )

    def test_old_token_version_is_rejected(self):
        """Token版本变化后旧Token应失效。"""
        token = create_access_token(self.user)

        self.user.invalidate_tokens()
        self.user.save(update_fields=["token_version"])

        request = self.create_request(f"Bearer {token}")

        with self.assertRaises(AuthenticationFailed):
            self.authentication.authenticate(request)