"""
-*- coding: utf-8 -*-
@File  : test_05_login.py
@Author: 61ackPink
@Time  : 2026/10/23
@Desc  : 用户登录功能测试
"""

from datetime import timedelta

from django.test import TestCase, override_settings
from rest_framework.exceptions import ValidationError

from apps.users.api.serializers import UserLoginSerializer
from apps.users.exceptions import UserLoginError
from apps.users.models import User
from apps.users.services import (
    TokenType,
    decode_token,
    login_user,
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
class UserLoginTests(TestCase):
    """用户登录功能测试。"""

    def create_user(
        self,
        *,
        username="LoginUser",
        password="SecurePassword123!",
        status=User.Status.ACTIVE,
    ):
        """创建登录测试用户。"""
        user = User(
            username=username,
            nickname="登录测试用户",
            email=f"{username.lower()}@example.com",
            status=status,
        )
        user.set_password(password)
        user.save()

        return user

    def test_active_user_can_login(self):
        """正常状态用户应登录成功并获得Token。"""
        user = self.create_user()

        result = login_user(
            username=user.username,
            password="SecurePassword123!",
        )

        access_payload = decode_token(
            result["access_token"],
            expected_type=TokenType.ACCESS,
        )
        refresh_payload = decode_token(
            result["refresh_token"],
            expected_type=TokenType.REFRESH,
        )

        self.assertEqual(result["user"].pk, user.pk)
        self.assertEqual(access_payload["user_id"], user.pk)
        self.assertEqual(refresh_payload["user_id"], user.pk)

        user.refresh_from_db()
        self.assertIsNotNone(user.last_login)

    def test_invalid_credentials_use_same_error(self):
        """用户不存在和密码错误应返回相同错误。"""
        user = self.create_user()

        with self.assertRaises(UserLoginError) as wrong_password:
            login_user(
                username=user.username,
                password="WrongPassword123!",
            )

        with self.assertRaises(UserLoginError) as missing_user:
            login_user(
                username="MissingUser",
                password="WrongPassword123!",
            )

        self.assertEqual(
            wrong_password.exception.code,
            "invalid_credentials",
        )
        self.assertEqual(
            missing_user.exception.code,
            "invalid_credentials",
        )
        self.assertEqual(
            wrong_password.exception.message,
            missing_user.exception.message,
        )

    def test_unavailable_account_cannot_login(self):
        """非正常状态用户不能登录。"""
        unavailable_statuses = [
            User.Status.PENDING_REVIEW,
            User.Status.PENDING_ACTIVATION,
            User.Status.DISABLED,
        ]

        for index, user_status in enumerate(unavailable_statuses):
            with self.subTest(user_status=user_status):
                user = self.create_user(
                    username=f"Unavailable{index}",
                    status=user_status,
                )

                with self.assertRaises(UserLoginError) as context:
                    login_user(
                        username=user.username,
                        password="SecurePassword123!",
                    )

                self.assertEqual(
                    context.exception.code,
                    "account_unavailable",
                )

    def test_login_serializer_returns_user_and_tokens(self):
        """登录序列化器应返回用户信息和Token。"""
        user = self.create_user()

        serializer = UserLoginSerializer(
            data={
                "username": user.username,
                "password": "SecurePassword123!",
            }
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)
        serializer.save()

        self.assertEqual(
            serializer.data["user"]["id"],
            user.pk,
        )
        self.assertIn("access_token", serializer.data)
        self.assertIn("refresh_token", serializer.data)
        self.assertNotIn("password", serializer.data)

    def test_login_serializer_converts_business_error(self):
        """登录业务异常应转换为序列化验证错误。"""
        serializer = UserLoginSerializer(
            data={
                "username": "MissingUser",
                "password": "WrongPassword123!",
            }
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)

        with self.assertRaises(ValidationError) as context:
            serializer.save()

        self.assertEqual(
            str(context.exception.detail["code"]),
            "invalid_credentials",
        )
        self.assertEqual(
            str(context.exception.detail["message"]),
            "用户名或密码错误。",
        )