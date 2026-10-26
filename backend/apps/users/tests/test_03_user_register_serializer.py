"""
-*- coding: utf-8 -*-
@File  : test_03_user_register_serializer.py
@Author: 61ackPink
@Time  : 2026/10/22
@Desc  : 用户注册序列化器测试
"""

from django.test import TestCase
from rest_framework.exceptions import ValidationError

from apps.users.api.serializers import UserRegisterSerializer
from apps.users.models import User
from apps.users.services import create_user


class UserRegisterSerializerTests(TestCase):
    """用户注册序列化器测试。"""

    def create_valid_data(self, **overrides):
        """创建合法的用户注册数据。"""
        register_data = {
            "username": "RegisterUser",
            "nickname": "注册用户",
            "email": "RegisterUser@Example.COM",
            "password": "SecurePassword123!",
            "password_confirm": "SecurePassword123!",
        }
        register_data.update(overrides)

        return register_data

    def test_valid_data_creates_user(self):
        """合法注册数据应当成功创建用户。"""
        serializer = UserRegisterSerializer(
            data=self.create_valid_data()
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)

        user = serializer.save()

        self.assertIsNotNone(user.pk)
        self.assertEqual(user.username, "RegisterUser")
        self.assertEqual(user.nickname, "注册用户")
        self.assertEqual(user.email, "registeruser@example.com")
        self.assertTrue(user.check_password("SecurePassword123!"))

    def test_password_confirmation_must_match(self):
        """两次输入的密码必须一致。"""
        serializer = UserRegisterSerializer(
            data=self.create_valid_data(
                password_confirm="DifferentPassword123!",
            )
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("password_confirm", serializer.errors)
        self.assertEqual(User.objects.count(), 0)

    def test_invalid_email_is_rejected(self):
        """格式错误的邮箱应在序列化阶段被拒绝。"""
        serializer = UserRegisterSerializer(
            data=self.create_valid_data(
                email="invalid-email",
            )
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("email", serializer.errors)
        self.assertEqual(User.objects.count(), 0)

    def test_weak_password_is_rejected(self):
        """不符合密码规则的密码不能创建用户。"""
        serializer = UserRegisterSerializer(
            data=self.create_valid_data(
                password="12345678",
                password_confirm="12345678",
            )
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)

        with self.assertRaises(ValidationError):
            serializer.save()

        self.assertEqual(User.objects.count(), 0)

    def test_password_fields_are_not_returned(self):
        """密码和确认密码不能出现在序列化结果中。"""
        serializer = UserRegisterSerializer(
            data=self.create_valid_data()
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)
        serializer.save()

        self.assertNotIn("password", serializer.data)
        self.assertNotIn("password_confirm", serializer.data)

    def test_protected_fields_cannot_be_set_during_registration(self):
        """注册者不能自行设置状态、角色或根管理员身份。"""
        serializer = UserRegisterSerializer(
            data=self.create_valid_data(
                status=User.Status.ACTIVE,
                role=1,
                is_root=True,
                token_version=999,
            )
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)

        user = serializer.save()

        self.assertEqual(user.status, User.Status.PENDING_REVIEW)
        self.assertIsNone(user.role)
        self.assertFalse(user.is_root)
        self.assertEqual(user.token_version, 1)

    def test_duplicate_username_is_rejected(self):
        """已经存在的用户名不能重复注册。"""
        create_user(
            username="RegisterUser",
            nickname="已有用户",
            email="existing@example.com",
            password="SecurePassword123!",
        )

        serializer = UserRegisterSerializer(
            data=self.create_valid_data()
        )

        self.assertFalse(
            serializer.is_valid()
        )
        self.assertIn(
            "username",
            serializer.errors,
        )
        self.assertEqual(
            str(serializer.errors["username"][0]),
            "这个用户名已经被使用。",
        )
        self.assertEqual(
            User.objects.filter(
                username="RegisterUser",
            ).count(),
            1,
        )

    def test_duplicate_email_is_rejected(self):
        """已经存在的邮箱不能重复注册。"""
        create_user(
            username="ExistingUser",
            nickname="已有用户",
            email="registeruser@example.com",
            password="SecurePassword123!",
        )

        serializer = UserRegisterSerializer(
            data=self.create_valid_data(
                username="AnotherUser",
            )
        )

        self.assertFalse(
            serializer.is_valid()
        )
        self.assertIn(
            "email",
            serializer.errors,
        )
        self.assertEqual(
            str(serializer.errors["email"][0]),
            "这个邮箱已经被使用。",
        )
        self.assertEqual(
            User.objects.filter(
                email="registeruser@example.com",
            ).count(),
            1,
        )
