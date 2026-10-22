"""
-*- coding: utf-8 -*-
@File  : test_03_role_page.py
@Author: 61ackPink
@Time  : 2026/10/22
@Desc  : RBAC 角色页面关联模型测试
"""

from django.db import models
from django.test import SimpleTestCase

from apps.rbac.models import Page, Role, RolePage


class RolePageModelTests(SimpleTestCase):
    """角色页面关联模型测试。"""

    def create_relation_instance(self):
        """创建不写入数据库的角色页面关联实例。"""
        role = Role(
            name="系统管理员",
            code="system_admin",
        )
        page = Page(
            name="用户管理",
            code="system_user",
            route_path="/system/users",
        )

        return RolePage(role=role, page=page)

    def test_string_representation(self):
        """关联模型字符串应包含角色名称和页面名称。"""
        relation = self.create_relation_instance()

        self.assertEqual(str(relation), "系统管理员 - 用户管理")

    def test_role_field_configuration(self):
        """角色外键应正确关联角色模型。"""
        role_field = RolePage._meta.get_field("role")

        self.assertEqual(role_field.remote_field.model, Role)
        self.assertEqual(role_field.remote_field.related_name, "page_relations")
        self.assertEqual(role_field.remote_field.on_delete, models.CASCADE)

    def test_page_field_configuration(self):
        """页面外键应正确关联页面模型。"""
        page_field = RolePage._meta.get_field("page")

        self.assertEqual(page_field.remote_field.model, Page)
        self.assertEqual(page_field.remote_field.related_name, "role_relations")
        self.assertEqual(page_field.remote_field.on_delete, models.CASCADE)

    def test_role_page_relation_is_unique(self):
        """同一角色不能重复关联同一个页面。"""
        unique_constraint = next(
            constraint
            for constraint in RolePage._meta.constraints
            if constraint.name == "rbac_unique_role_page"
        )

        self.assertEqual(
            tuple(unique_constraint.fields),
            ("role", "page"),
        )

    def test_role_pages_field_uses_intermediate_model(self):
        """角色页面字段应使用 RolePage 作为中间模型。"""
        pages_field = Role._meta.get_field("pages")

        self.assertEqual(pages_field.remote_field.model, Page)
        self.assertEqual(pages_field.remote_field.through, RolePage)
        self.assertEqual(pages_field.remote_field.related_name, "roles")
        self.assertTrue(pages_field.blank)

    def test_created_at_is_automatically_recorded(self):
        """创建关联时应自动记录授权时间。"""
        created_at_field = RolePage._meta.get_field("created_at")

        self.assertTrue(created_at_field.auto_now_add)

    def test_database_table_name(self):
        """角色页面关联表应使用下划线分隔名称。"""
        self.assertEqual(
            RolePage._meta.db_table,
            "rbac_role_page",
        )
