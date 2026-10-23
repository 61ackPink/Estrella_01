"""
-*- coding: utf-8 -*-
@File  : test_07_token_refresh.py
@Author: 61ackPink
@Time  : 2026/10/23
@Desc  : JWT Token刷新功能测试
"""

from datetime import timedelta

import jwt
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.users.api.serializers import TokenRefreshSerializer
from apps.users.exceptions import UserLoginError
from apps.users.models import User
from apps.users.services import (
    TokenType,
    create_access_token,
    create_refresh_token,
    decode_token,
    refresh_access_token,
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
class TokenRefreshTests(TestCase):
    """JWT Token刷新功能测试。"""

    def setUp(self):
        """创建正常状态的测试用户。"""
        self.user = User(
            username="RefreshUser",
            nickname="Token刷新测试用户",
            status=User.Status.ACTIVE,
        )
        self.user.set_password("SecurePassword123!")
        self.user.save()

    def test_valid_refresh_token_creates_access_token(self):
        """有效Refresh Token应签发新的Access Token。"""
        refresh_token = create_refresh_token(self.user)

        result = refresh_access_token(
            refresh_token=refresh_token,
        )
        payload = decode_token(
            result["access_token"],
            expected_type=TokenType.ACCESS,
        )

        self.assertEqual(payload["user_id"], self.user.pk)
        self.assertEqual(payload["ver"], self.user.token_version)

    def test_access_token_cannot_refresh_token(self):
        """Access Token不能用于刷新Token。"""
        access_token = create_access_token(self.user)

        with self.assertRaises(UserLoginError) as context:
            refresh_access_token(
                refresh_token=access_token,
            )

        self.assertEqual(
            context.exception.code,
            "invalid_refresh_token",
        )

    def test_expired_refresh_token_is_rejected(self):
        """已经过期的Refresh Token应被拒绝。"""
        issued_at = timezone.now() - timedelta(days=2)

        payload = {
            "user_id": self.user.pk,
            "type": TokenType.REFRESH,
            "ver": self.user.token_version,
            "jti": "expired-refresh-token",
            "iat": issued_at,
            "exp": issued_at + timedelta(days=1),
        }

        refresh_token = jwt.encode(
            payload,
            TEST_JWT_CONFIG["SECRET_KEY"],
            algorithm=TEST_JWT_CONFIG["ALGORITHM"],
        )

        with self.assertRaises(UserLoginError) as context:
            refresh_access_token(
                refresh_token=refresh_token,
            )

        self.assertEqual(
            context.exception.code,
            "refresh_token_expired",
        )

    def test_old_token_version_is_rejected(self):
        """用户Token版本变化后旧Refresh Token应失效。"""
        refresh_token = create_refresh_token(self.user)

        self.user.invalidate_tokens()
        self.user.save(update_fields=["token_version"])

        with self.assertRaises(UserLoginError) as context:
            refresh_access_token(
                refresh_token=refresh_token,
            )

        self.assertEqual(
            context.exception.code,
            "refresh_token_revoked",
        )

    def test_disabled_user_cannot_refresh_token(self):
        """已停用用户不能刷新Token。"""
        refresh_token = create_refresh_token(self.user)

        self.user.status = User.Status.DISABLED
        self.user.save(update_fields=["status"])

        with self.assertRaises(UserLoginError) as context:
            refresh_access_token(
                refresh_token=refresh_token,
            )

        self.assertEqual(
            context.exception.code,
            "account_unavailable",
        )

    def test_serializer_returns_new_access_token(self):
        """刷新序列化器应返回新的Access Token。"""
        refresh_token = create_refresh_token(self.user)

        serializer = TokenRefreshSerializer(
            data={
                "refresh_token": refresh_token,
            }
        )

        self.assertTrue(
            serializer.is_valid(),
            serializer.errors,
        )
        serializer.save()

        self.assertIn(
            "access_token",
            serializer.data,
        )
        self.assertNotIn(
            "refresh_token",
            serializer.data,
        )

    def test_serializer_converts_business_error(self):
        """业务异常应转换为序列化验证错误。"""
        serializer = TokenRefreshSerializer(
            data={
                "refresh_token": "invalid-token",
            }
        )

        self.assertTrue(
            serializer.is_valid(),
            serializer.errors,
        )

        with self.assertRaises(ValidationError) as context:
            serializer.save()

        self.assertEqual(
            str(context.exception.detail["code"]),
            "invalid_refresh_token",
        )