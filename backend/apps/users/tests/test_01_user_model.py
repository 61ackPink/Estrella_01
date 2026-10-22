"""
-*- coding: utf-8 -*-
@File  : tests.py
@Author: 61ackPink
@Time  : 2026/10/22
@Desc  : 用户模块测试
"""

from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.db import models
from django.test import SimpleTestCase

from apps.users.models import User, user_upload_avatar_path


class UserModelTests(SimpleTestCase):
    """用户基础模型测试。"""

    def create_user_instance(self, **overrides):
        """创建不写入数据库的用户实例。"""
        user_data = {
            "username": "TestUser",
            "nickname": "测试用户",
            "email": "61ackPink@Example.COM",
        }
        user_data.update(overrides)

        user = User(**user_data)
        user.set_password("TestPassword123!")

        return user

    def test_valid_username_allows_uppercase_letters(self):
        """用户名允许包含大写英文字母。"""
        user = self.create_user_instance(username="61ackPink")

        user.full_clean(validate_unique=False)

    def test_invalid_username_is_rejected(self):
        """不符合格式的用户名应当验证失败。"""
        user = self.create_user_instance(username="错误 用户名")

        with self.assertRaises(ValidationError):
            user.full_clean(validate_unique=False)

    def test_password_is_stored_as_hash(self):
        """设置密码后不能保存明文，并且可以正确验证。"""
        user = User(username="PasswordUser", nickname="密码测试")
        raw_password = "TestPassword123!"

        user.set_password(raw_password)

        self.assertNotEqual(user.password, raw_password)
        self.assertTrue(user.check_password(raw_password))
        self.assertFalse(user.check_password("WrongPassword"))
        self.assertIsNotNone(user.password_changed_at)

    def test_save_cleans_username_and_email(self):
        """保存前应清理用户名空白并统一邮箱大小写。"""
        user = self.create_user_instance(
            username="  TestUser  ",
            email="  TestUser@Example.COM  ",
        )

        # 本测试只验证 save() 中的数据清理逻辑，不写入数据库。
        with patch.object(models.Model, "save") as mocked_save:
            user.save()

        self.assertEqual(user.username, "TestUser")
        self.assertEqual(user.email, "testuser@example.com")
        mocked_save.assert_called_once()

    def test_only_active_user_can_login(self):
        """只有正常状态的用户允许登录。"""
        user = self.create_user_instance()

        user.status = User.Status.PENDING_REVIEW
        self.assertFalse(user.can_login())

        user.status = User.Status.PENDING_ACTIVATION
        self.assertFalse(user.can_login())

        user.status = User.Status.ACTIVE
        self.assertTrue(user.can_login())

        user.status = User.Status.DISABLED
        self.assertFalse(user.can_login())

    def test_invalidate_tokens_increases_version(self):
        """撤销旧 Token 时应增加 Token 版本号。"""
        user = self.create_user_instance()
        original_version = user.token_version

        user.invalidate_tokens()

        self.assertEqual(user.token_version, original_version + 1)

    def test_avatar_path_uses_random_filename(self):
        """头像路径应使用随机文件名并保留扩展名。"""
        first_path = user_upload_avatar_path(None, "avatar.PNG")
        second_path = user_upload_avatar_path(None, "avatar.PNG")

        self.assertTrue(first_path.startswith("users/avatars/"))
        self.assertTrue(first_path.endswith(".png"))
        self.assertNotEqual(first_path, second_path)

    def test_role_field_configuration(self):
        """用户角色字段应正确关联 RBAC 角色模型。"""
        role_field = User._meta.get_field("role")

        self.assertEqual(role_field.remote_field.model._meta.label, "rbac.Role")
        self.assertEqual(role_field.remote_field.related_name, "users")
        self.assertEqual(role_field.remote_field.on_delete, models.PROTECT)
        self.assertTrue(role_field.null)
        self.assertTrue(role_field.blank)