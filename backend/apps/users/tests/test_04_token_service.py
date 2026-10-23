"""
-*- coding: utf-8 -*-
@File  : test_04_token_service.py
@Author: 61ackPink
@Time  : 2026/10/23
@Desc  : JWT Token服务测试
"""

from datetime import timedelta

import jwt
from django.test import SimpleTestCase, override_settings
from django.utils import timezone

from apps.users.models import User
from apps.users.services import (
    TokenType,
    create_access_token,
    create_refresh_token,
    create_token_pair,
    decode_token,
)


TEST_JWT_CONFIG = {
    "SECRET_KEY": "test-jwt-secret-key-for-hs256-at-least-32-bytes",
    "ALGORITHM": "HS256",
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=30),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
}


@override_settings(JWT_CONFIG=TEST_JWT_CONFIG)
class TokenServiceTests(SimpleTestCase):
    """JWT Token服务测试。"""

    def create_user_instance(self):
        """创建不写入数据库的用户实例。"""
        return User(
            id=1,
            username="TokenUser",
            nickname="Token测试用户",
            token_version=3,
            status=User.Status.ACTIVE,
        )

    def create_payload(self, **overrides):
        """创建完整的测试Token载荷。"""
        issued_at = timezone.now()

        payload = {
            "user_id": 1,
            "type": TokenType.ACCESS,
            "ver": 3,
            "jti": "test-token-id",
            "iat": issued_at,
            "exp": issued_at + timedelta(minutes=30),
        }
        payload.update(overrides)

        return payload

    def test_create_access_token(self):
        """Access Token应包含正确的用户和类型信息。"""
        user = self.create_user_instance()

        token = create_access_token(user)
        payload = decode_token(
            token,
            expected_type=TokenType.ACCESS,
        )

        self.assertEqual(payload["user_id"], user.pk)
        self.assertEqual(payload["type"], TokenType.ACCESS)
        self.assertEqual(payload["ver"], user.token_version)
        self.assertTrue(payload["jti"])
        self.assertGreater(payload["exp"], payload["iat"])

    def test_create_refresh_token(self):
        """Refresh Token应包含正确的Token类型。"""
        user = self.create_user_instance()

        token = create_refresh_token(user)
        payload = decode_token(
            token,
            expected_type=TokenType.REFRESH,
        )

        self.assertEqual(payload["user_id"], user.pk)
        self.assertEqual(payload["type"], TokenType.REFRESH)
        self.assertEqual(payload["ver"], user.token_version)

    def test_create_token_pair(self):
        """Token对应该包含Access Token和Refresh Token。"""
        user = self.create_user_instance()

        token_pair = create_token_pair(user)

        access_payload = decode_token(
            token_pair["access_token"],
            expected_type=TokenType.ACCESS,
        )
        refresh_payload = decode_token(
            token_pair["refresh_token"],
            expected_type=TokenType.REFRESH,
        )

        self.assertEqual(
            access_payload["type"],
            TokenType.ACCESS,
        )
        self.assertEqual(
            refresh_payload["type"],
            TokenType.REFRESH,
        )
        self.assertNotEqual(
            access_payload["jti"],
            refresh_payload["jti"],
        )

    def test_unsaved_user_cannot_receive_token(self):
        """未保存的用户不能签发Token。"""
        user = User(
            username="UnsavedUser",
            nickname="未保存用户",
        )

        with self.assertRaises(ValueError):
            create_access_token(user)

    def test_wrong_token_type_is_rejected(self):
        """Refresh Token不能作为Access Token使用。"""
        user = self.create_user_instance()
        refresh_token = create_refresh_token(user)

        with self.assertRaises(jwt.InvalidTokenError):
            decode_token(
                refresh_token,
                expected_type=TokenType.ACCESS,
            )

    def test_invalid_signature_is_rejected(self):
        """使用错误密钥签名的Token应被拒绝。"""
        token = jwt.encode(
            self.create_payload(),
            "wrong-test-secret-key-for-hs256-at-least-32-bytes",
            algorithm="HS256",
        )

        with self.assertRaises(jwt.InvalidSignatureError):
            decode_token(token)

    def test_expired_token_is_rejected(self):
        """已经过期的Token应被拒绝。"""
        issued_at = timezone.now() - timedelta(hours=1)

        token = jwt.encode(
            self.create_payload(
                iat=issued_at,
                exp=issued_at + timedelta(minutes=30),
            ),
            TEST_JWT_CONFIG["SECRET_KEY"],
            algorithm=TEST_JWT_CONFIG["ALGORITHM"],
        )

        with self.assertRaises(jwt.ExpiredSignatureError):
            decode_token(token)

    def test_missing_required_claim_is_rejected(self):
        """缺少必要字段的Token应被拒绝。"""
        payload = self.create_payload()
        payload.pop("jti")

        token = jwt.encode(
            payload,
            TEST_JWT_CONFIG["SECRET_KEY"],
            algorithm=TEST_JWT_CONFIG["ALGORITHM"],
        )

        with self.assertRaises(jwt.MissingRequiredClaimError):
            decode_token(token)