"""
-*- coding: utf-8 -*-
@File  : test_02_page.py
@Author: 61ackPink
@Time  : 2026/10/22
@Desc  : RBAC 页面模型测试
"""

from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.db import models
from django.test import SimpleTestCase

from apps.rbac.models import Page


class PageModelTests(SimpleTestCase):
    """页面模型测试。"""

    def create_page_instance(self, **overrides):
        """创建不写入数据库的页面实例。"""
        page_data = {
            "name": "用户管理",
            "code": "system_user",
            "route_path": "/system/users",
            "component_key": "user-management",
        }
        page_data.update(overrides)

        return Page(**page_data)

    def test_valid_page_passes_validation(self):
        """合法页面数据应通过模型验证。"""
        page = self.create_page_instance()

        page.full_clean(validate_unique=False)

    def test_invalid_page_type_is_rejected(self):
        """不在选项范围内的页面类型应验证失败。"""
        page = self.create_page_instance(page_type="unknown")

        with self.assertRaises(ValidationError):
            page.full_clean(validate_unique=False)

    def test_save_cleans_page_fields(self):
        """保存前应清理名称、编码和路由路径。"""
        page = self.create_page_instance(
            name="  用户管理  ",
            code="  SYSTEM_USER  ",
            route_path="  /system/users  ",
        )

        with patch.object(models.Model, "save") as mocked_save:
            page.save()

        self.assertEqual(page.name, "用户管理")
        self.assertEqual(page.code, "system_user")
        self.assertEqual(page.route_path, "/system/users")
        self.assertEqual(page.component_key, "user-management")
        mocked_save.assert_called_once()

    def test_active_page_can_be_accessed(self):
        """启用页面应当允许访问。"""
        page = self.create_page_instance(is_active=True)

        self.assertTrue(page.can_access())

    def test_inactive_page_cannot_be_accessed(self):
        """停用页面应当禁止访问。"""
        page = self.create_page_instance(is_active=False)

        self.assertFalse(page.can_access())

    def test_string_representation_returns_name(self):
        """页面字符串表示应返回页面名称。"""
        page = self.create_page_instance(name="角色管理")

        self.assertEqual(str(page), "角色管理")

    def test_default_values(self):
        """新页面应具有正确的默认配置。"""
        page = self.create_page_instance()

        self.assertEqual(page.page_type, Page.Type.PAGE)
        self.assertIsNone(page.parent_id)
        self.assertEqual(page.icon, "")
        self.assertEqual(page.sort_order, 0)
        self.assertTrue(page.is_visible)
        self.assertTrue(page.is_active)

    def test_page_requires_component_key(self):
        """普通页面必须设置前端组件标识。"""
        page = self.create_page_instance(component_key=None)

        with self.assertRaises(ValidationError) as context:
            page.full_clean(validate_unique=False)

        self.assertEqual(
            context.exception.message_dict["component_key"],
            ["普通页面必须选择前端组件。"],
        )

    def test_directory_cannot_set_component_key(self):
        """目录不能设置前端组件标识。"""
        page = self.create_page_instance(
            page_type=Page.Type.DIRECTORY,
            component_key="user-management",
        )

        with self.assertRaises(ValidationError) as context:
            page.full_clean(validate_unique=False)

        self.assertEqual(
            context.exception.message_dict["component_key"],
            ["目录不能设置前端组件。"],
        )

    def test_component_key_format_is_checked(self):
        """组件标识只能使用小写字母、数字和短横线。"""
        page = self.create_page_instance(
            component_key="User_Management",
        )

        with self.assertRaises(ValidationError) as context:
            page.full_clean(validate_unique=False)

        self.assertEqual(
            context.exception.message_dict["component_key"],
            ["组件标识只能包含小写字母、数字和短横线。"],
        )

    def test_directory_component_key_is_saved_as_null(self):
        """目录保存时统一清空前端组件标识。"""
        page = self.create_page_instance(
            page_type=Page.Type.DIRECTORY,
            component_key="",
        )

        with patch.object(models.Model, "save"):
            page.save()

        self.assertIsNone(page.component_key)

    def test_parent_field_configuration(self):
        """上级页面字段应支持页面层级并保护父级数据。"""
        parent_field = Page._meta.get_field("parent")

        self.assertEqual(parent_field.remote_field.model, Page)
        self.assertEqual(parent_field.remote_field.related_name, "children")
        self.assertEqual(parent_field.remote_field.on_delete, models.PROTECT)
        self.assertTrue(parent_field.null)
        self.assertTrue(parent_field.blank)
