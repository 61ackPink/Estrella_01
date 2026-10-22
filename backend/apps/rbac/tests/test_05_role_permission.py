"""
-*- coding: utf-8 -*-
@File  : test_05_role_permission.py
@Author: 61ackPink
@Time  : 2026/10/22
@Desc  : RBAC 角色权限关联模型测试
"""

from django.db import models
from django.test import SimpleTestCase

from apps.rbac.models import Permission, Role, RolePermission


class RolePermissionModelTests(SimpleTestCase):
    """角色权限关联模型测试。"""

    def create_relation_instance(self):
        """创建不写入数据库的角色权限关联实例。"""
        role = Role(
            name="系统管理员",
            code="system_admin",
        )
        permission = Permission(
            name="新增用户",
            code="users.create",
        )

        return RolePermission(
            role=role,
            permission=permission,
        )

    def test_string_representation(self):
        """关联模型字符串应包含角色和权限名称。"""
        relation = self.create_relation_instance()

        self.assertEqual(str(relation), "系统管理员 - 新增用户")

    def test_role_field_configuration(self):
        """角色外键应正确关联角色模型。"""
        role_field = RolePermission._meta.get_field("role")

        self.assertEqual(role_field.remote_field.model, Role)
        self.assertEqual(
            role_field.remote_field.related_name,
            "permission_relations",
        )
        self.assertEqual(
            role_field.remote_field.on_delete,
            models.CASCADE,
        )

    def test_permission_field_configuration(self):
        """权限外键应正确关联权限模型。"""
        permission_field = RolePermission._meta.get_field("permission")

        self.assertEqual(
            permission_field.remote_field.model,
            Permission,
        )
        self.assertEqual(
            permission_field.remote_field.related_name,
            "role_relations",
        )
        self.assertEqual(
            permission_field.remote_field.on_delete,
            models.CASCADE,
        )

    def test_role_permission_relation_is_unique(self):
        """同一角色不能重复关联同一个操作权限。"""
        unique_constraint = next(
            constraint
            for constraint in RolePermission._meta.constraints
            if constraint.name == "rbac_unique_role_permission"
        )

        self.assertEqual(
            tuple(unique_constraint.fields),
            ("role", "permission"),
        )

    def test_role_permissions_field_uses_intermediate_model(self):
        """角色权限字段应使用 RolePermission 作为中间模型。"""
        permissions_field = Role._meta.get_field("permissions")

        self.assertEqual(
            permissions_field.remote_field.model,
            Permission,
        )
        self.assertEqual(
            permissions_field.remote_field.through,
            RolePermission,
        )
        self.assertEqual(
            permissions_field.remote_field.related_name,
            "roles",
        )
        self.assertTrue(permissions_field.blank)

    def test_created_at_is_automatically_recorded(self):
        """创建关联时应自动记录授权时间。"""
        created_at_field = RolePermission._meta.get_field("created_at")

        self.assertTrue(created_at_field.auto_now_add)

    def test_database_table_name(self):
        """角色权限关联表应使用下划线分隔名称。"""
        self.assertEqual(
            RolePermission._meta.db_table,
            "rbac_role_permission",
        )
