"""
-*- coding: utf-8 -*-
@File  : test_04_permission.py
@Author: 61ackPink
@Time  : 2026/10/22
@Desc  : RBAC 操作权限模型测试
"""

from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.db import models
from django.test import SimpleTestCase

from apps.rbac.models import Page, Permission


class PermissionModelTests(SimpleTestCase):
    """操作权限模型测试。"""

    def create_permission_instance(self, **overrides):
        """创建不写入数据库的权限实例。"""
        permission_data = {
            "name": "查看用户",
            "code": "users.view",
            "description": "允许查看用户列表和用户详情。",
        }
        permission_data.update(overrides)

        return Permission(**permission_data)

    def test_valid_permission_passes_validation(self):
        """合法权限数据应通过模型验证。"""
        permission = self.create_permission_instance()

        permission.full_clean(validate_unique=False)

    def test_invalid_permission_code_is_rejected(self):
        """不符合格式的权限编码应验证失败。"""
        invalid_codes = [
            "Users.view",       # 不允许大写字母
            "users.View",       # 操作部分不允许大写字母
            "users-view",       # 必须使用点分隔
            "users",            # 必须包含模块和操作
            "1users.view",      # 必须以小写字母开头
            "用户.查看",         # 不允许中文
        ]

        for code in invalid_codes:
            with self.subTest(code=code):
                permission = self.create_permission_instance(code=code)

                with self.assertRaises(ValidationError):
                    permission.full_clean(validate_unique=False)

    def test_save_cleans_name_and_normalizes_code(self):
        """保存前应清理权限名称并将编码转为小写。"""
        permission = self.create_permission_instance(
            name="  新增用户  ",
            code="  USERS.CREATE  ",
        )

        with patch.object(models.Model, "save") as mocked_save:
            permission.save()

        self.assertEqual(permission.name, "新增用户")
        self.assertEqual(permission.code, "users.create")
        mocked_save.assert_called_once()

    def test_active_permission_can_be_used(self):
        """启用权限应当有效。"""
        permission = self.create_permission_instance(is_active=True)

        self.assertTrue(permission.can_use())

    def test_inactive_permission_cannot_be_used(self):
        """停用权限应当无效。"""
        permission = self.create_permission_instance(is_active=False)

        self.assertFalse(permission.can_use())

    def test_string_representation_returns_name(self):
        """权限字符串表示应返回权限名称。"""
        permission = self.create_permission_instance(name="删除用户")

        self.assertEqual(str(permission), "删除用户")

    def test_default_values(self):
        """新权限应具有正确的默认配置。"""
        permission = self.create_permission_instance()

        self.assertIsNone(permission.page_id)
        self.assertEqual(permission.description, "允许查看用户列表和用户详情。")
        self.assertFalse(permission.is_system)
        self.assertTrue(permission.is_active)

    def test_page_field_configuration(self):
        """所属页面字段应正确关联页面模型。"""
        page_field = Permission._meta.get_field("page")

        self.assertEqual(page_field.remote_field.model, Page)
        self.assertEqual(page_field.remote_field.related_name, "permissions")
        self.assertEqual(page_field.remote_field.on_delete, models.PROTECT)
        self.assertTrue(page_field.null)
        self.assertTrue(page_field.blank)