"""
-*- coding: utf-8 -*-
@File  : test_16_integrity_conflicts.py
@Author: 61ackPink
@Time  : 2026/11/18
@Desc  : RBAC 并发唯一约束冲突转换测试
"""

from unittest.mock import patch

from django.db import IntegrityError
from django.test import TestCase
from rest_framework.exceptions import ValidationError

from apps.rbac.api.serializers import RoleCreateSerializer
from apps.rbac.exceptions import (
    PageManageError,
    PermissionManageError,
    RoleManageError,
)
from apps.rbac.models import Page, Permission, Role
from apps.rbac.services import (
    create_page,
    create_permission,
    create_role,
    update_permission,
    update_role,
)
from apps.users.models import User


class RBACIntegrityConflictTests(TestCase):
    """只把已确认字段的唯一冲突转换为稳定业务错误。"""

    def setUp(self):
        """创建日志操作人。"""
        self.operator = User.objects.create(
            username="IntegrityRoot",
            nickname="完整性测试",
            status=User.Status.ACTIVE,
            is_root=True,
        )

    def test_role_create_name_conflict_has_stable_error(self):
        """角色预校验后出现同名数据时返回名称冲突。"""
        Role.objects.create(
            name="并发角色",
            code="existing_role",
        )

        with patch.object(Role, "full_clean", return_value=None):
            with self.assertRaises(RoleManageError) as context:
                create_role(
                    name="并发角色",
                    code="new_role",
                    operator=self.operator,
                )

        self.assertEqual(context.exception.code, "role_name_conflict")
        self.assertEqual(
            context.exception.message,
            "这个角色名称已经被使用。",
        )

    def test_role_update_code_conflict_has_stable_error(self):
        """角色修改期间出现编码冲突时回滚并返回编码冲突。"""
        existing_role = Role.objects.create(
            name="已有角色",
            code="existing_code",
        )
        target_role = Role.objects.create(
            name="待修改角色",
            code="target_code",
        )

        with patch.object(Role, "full_clean", return_value=None):
            with self.assertRaises(RoleManageError) as context:
                update_role(
                    role_id=target_role.pk,
                    code=existing_role.code,
                    operator=self.operator,
                )

        self.assertEqual(context.exception.code, "role_code_conflict")
        target_role.refresh_from_db()
        self.assertEqual(target_role.code, "target_code")

    def test_page_create_code_conflict_has_stable_error(self):
        """页面编码并发冲突应转换为页面业务错误。"""
        Page.objects.create(
            name="已有页面",
            code="existing_page",
            component_key="existing-page",
        )

        with patch.object(Page, "full_clean", return_value=None):
            with self.assertRaises(PageManageError) as context:
                create_page(
                    name="新页面",
                    code="existing_page",
                    component_key="new-page",
                    operator=self.operator,
                )

        self.assertEqual(context.exception.code, "page_code_conflict")

    def test_permission_update_code_conflict_has_stable_error(self):
        """权限编码并发冲突应回滚并转换为权限业务错误。"""
        existing_permission = Permission.objects.create(
            name="已有权限",
            code="integrity.existing",
        )
        target_permission = Permission.objects.create(
            name="待修改权限",
            code="integrity.target",
        )

        with patch.object(Permission, "full_clean", return_value=None):
            with self.assertRaises(PermissionManageError) as context:
                update_permission(
                    permission_id=target_permission.pk,
                    code=existing_permission.code,
                    operator=self.operator,
                )

        self.assertEqual(
            context.exception.code,
            "permission_code_conflict",
        )
        target_permission.refresh_from_db()
        self.assertEqual(target_permission.code, "integrity.target")

    def test_role_serializer_converts_late_conflict(self):
        """序列化通过后出现冲突时仍返回统一字段化业务详情。"""
        serializer = RoleCreateSerializer(
            data={
                "name": "序列化并发角色",
                "code": "serializer_race",
            }
        )
        self.assertTrue(serializer.is_valid(), serializer.errors)
        Role.objects.create(
            name="后来写入的角色",
            code="serializer_race",
        )

        with patch.object(Role, "full_clean", return_value=None):
            with self.assertRaises(ValidationError) as context:
                serializer.save(operator=self.operator)

        self.assertEqual(
            str(context.exception.detail["code"]),
            "role_code_conflict",
        )
        self.assertEqual(
            str(context.exception.detail["message"]),
            "这个角色编码已经被使用。",
        )

    def test_non_unique_integrity_error_is_not_misreported(self):
        """非唯一约束错误不能被转换成角色重复。"""
        with patch.object(Role, "full_clean", return_value=None):
            with patch.object(
                Role,
                "save",
                side_effect=IntegrityError(
                    1452,
                    "foreign key constraint failed",
                ),
            ):
                with self.assertRaises(IntegrityError) as context:
                    create_role(
                        name="非唯一错误角色",
                        code="non_unique_error",
                        operator=self.operator,
                    )

        self.assertEqual(context.exception.args[0], 1452)
