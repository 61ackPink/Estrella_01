"""
-*- coding: utf-8 -*-
@File  : test_01_role.py
@Author: 61ackPink
@Time  : 2026/10/22
@Desc  : RBAC 角色模型测试
"""

from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.db import models
from django.test import SimpleTestCase

from apps.rbac.models import Role


class RoleModelTests(SimpleTestCase):
    """角色模型测试。"""

    def create_role_instance(self, **overrides):
        """创建不写入数据库的角色实例。"""
        role_data = {
            "name": "普通员工",
            "code": "employee",
            "description": "普通员工角色",
        }
        role_data.update(overrides)

        return Role(**role_data)

    def test_valid_role_passes_validation(self):
        """合法角色数据应通过模型验证。"""
        role = self.create_role_instance()

        role.full_clean(validate_unique=False)

    def test_invalid_role_code_is_rejected(self):
        """不符合格式的角色编码应验证失败。"""
        invalid_codes = [
            "Admin",
            "1admin",
            "admin-role",
            "管理员",
            "a",
        ]

        for code in invalid_codes:
            with self.subTest(code=code):
                role = self.create_role_instance(code=code)

                with self.assertRaises(ValidationError):
                    role.full_clean(validate_unique=False)

    def test_save_cleans_name_and_normalizes_code(self):
        """保存前应清理角色名称并将编码转为小写。"""
        role = self.create_role_instance(
            name="  管理员  ",
            code="  ADMIN  ",
        )

        with patch.object(models.Model, "save") as mocked_save:
            role.save()

        self.assertEqual(role.name, "管理员")
        self.assertEqual(role.code, "admin")
        mocked_save.assert_called_once()

    def test_active_role_can_be_assigned(self):
        """启用角色可以分配给用户。"""
        role = self.create_role_instance(is_active=True)

        self.assertTrue(role.can_assign())

    def test_inactive_role_cannot_be_assigned(self):
        """停用角色不能继续分配给用户。"""
        role = self.create_role_instance(is_active=False)

        self.assertFalse(role.can_assign())

    def test_string_representation_returns_name(self):
        """角色字符串表示应返回角色名称。"""
        role = self.create_role_instance(name="授权管理员")

        self.assertEqual(str(role), "授权管理员")

    def test_default_values(self):
        """新角色应具有正确的默认状态。"""
        role = self.create_role_instance()

        self.assertFalse(role.is_system)
        self.assertTrue(role.is_active)
        self.assertEqual(role.description, "普通员工角色")