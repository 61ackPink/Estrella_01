"""
-*- coding: utf-8 -*-
@File  : test_18_integrity_conflicts.py
@Author: 61ackPink
@Time  : 2026/11/18
@Desc  : 用户并发唯一约束冲突转换测试
"""

from unittest.mock import patch

from django.test import TestCase
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIRequestFactory

from apps.users.api.serializers import (
    UserRegisterSerializer,
    UserUpdateSerializer,
)
from apps.users.models import User


class UserIntegrityConflictTests(TestCase):
    """用户预校验后的唯一冲突应保持字段错误结构。"""

    def test_registration_username_conflict_after_validation(self):
        """注册校验后出现同名用户时返回 username 字段错误。"""
        serializer = UserRegisterSerializer(
            data={
                "username": "ConcurrentUser",
                "nickname": "并发用户",
                "password": "SecurePassword123!",
                "password_confirm": "SecurePassword123!",
            }
        )
        self.assertTrue(serializer.is_valid(), serializer.errors)
        User.objects.create(
            username="ConcurrentUser",
            nickname="后来写入的用户",
            status=User.Status.ACTIVE,
        )

        with patch.object(User, "full_clean", return_value=None):
            with self.assertRaises(ValidationError) as context:
                serializer.save()

        self.assertEqual(
            str(context.exception.detail["username"][0]),
            "这个用户名已经被使用。",
        )

    def test_profile_email_conflict_after_validation(self):
        """资料校验后出现同邮箱用户时返回 email 字段错误。"""
        user = User.objects.create(
            username="ProfileConflict",
            nickname="资料用户",
            email="old-conflict@example.com",
            status=User.Status.ACTIVE,
        )
        request = APIRequestFactory().patch("/api/users/me/")
        request.user = user
        serializer = UserUpdateSerializer(
            user,
            data={"email": "race-conflict@example.com"},
            partial=True,
            context={
                "request": request,
                "audit_context": {},
            },
        )
        self.assertTrue(serializer.is_valid(), serializer.errors)
        User.objects.create(
            username="LaterEmailOwner",
            nickname="后来邮箱用户",
            email="race-conflict@example.com",
            status=User.Status.ACTIVE,
        )

        with self.assertRaises(ValidationError) as context:
            serializer.save()

        self.assertEqual(
            str(context.exception.detail["email"][0]),
            "这个邮箱已经被使用。",
        )
        user.refresh_from_db()
        self.assertEqual(user.email, "old-conflict@example.com")
