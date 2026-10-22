"""
-*- coding: utf-8 -*-
@File  : test_02_user_service.py
@Author: 61ackPink
@Time  : 2026/10/22
@Desc  : 用户业务服务测试
"""

from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.users.models import User
from apps.users.services import create_user


class CreateUserServiceTests(TestCase):
    """用户创建服务测试。"""

    def test_create_user_successfully(self):
        """应当创建用户并正确处理基础数据。"""
        raw_password = "SecurePassword123!"

        user = create_user(
            username="  NewUser  ",
            password=raw_password,
            nickname="  新用户  ",
            email="  NewUser@Example.COM  ",
        )

        self.assertIsNotNone(user.pk)
        self.assertEqual(user.username, "NewUser")
        self.assertEqual(user.nickname, "新用户")
        self.assertEqual(user.email, "newuser@example.com")
        self.assertTrue(user.check_password(raw_password))
        self.assertNotEqual(user.password, raw_password)
        self.assertIsNotNone(user.password_changed_at)

    def test_created_user_uses_safe_defaults(self):
        """公开创建的用户不能直接获得角色或管理员身份。"""
        user = create_user(
            username="SafeUser",
            password="SecurePassword123!",
            nickname="安全用户",
        )

        self.assertEqual(user.status, User.Status.PENDING_REVIEW)
        self.assertIsNone(user.role)
        self.assertFalse(user.is_root)
        self.assertEqual(user.token_version, 1)

    def test_email_can_be_empty(self):
        """注册用户可以暂时不填写邮箱。"""
        user = create_user(
            username="NoEmailUser",
            password="SecurePassword123!",
            nickname="无邮箱用户",
        )

        self.assertIsNone(user.email)

    def test_weak_password_is_rejected(self):
        """不符合密码规则的密码应被拒绝。"""
        with self.assertRaises(ValidationError):
            create_user(
                username="WeakPasswordUser",
                password="12345678",
                nickname="弱密码用户",
            )

        self.assertFalse(
            User.objects.filter(username="WeakPasswordUser").exists()
        )

    def test_invalid_username_is_rejected(self):
        """不符合格式的用户名不应写入数据库。"""
        with self.assertRaises(ValidationError):
            create_user(
                username="错误 用户名",
                password="SecurePassword123!",
                nickname="错误用户",
            )

        self.assertEqual(User.objects.count(), 0)

    def test_duplicate_username_is_rejected(self):
        """用户名不能重复注册。"""
        create_user(
            username="DuplicateUser",
            password="SecurePassword123!",
            nickname="第一个用户",
        )

        with self.assertRaises(ValidationError):
            create_user(
                username="DuplicateUser",
                password="AnotherPassword123!",
                nickname="第二个用户",
            )

        self.assertEqual(
            User.objects.filter(username="DuplicateUser").count(),
            1,
        )