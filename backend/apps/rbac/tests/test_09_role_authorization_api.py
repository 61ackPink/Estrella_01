"""
-*- coding: utf-8 -*-
@File  : test_09_role_authorization_api.py
@Author: 61ackPink
@Time  : 2026/11/06
@Desc  : 角色授权接口测试
"""

from unittest.mock import patch

from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.audit.models import OperationLog
from apps.rbac.models import Page, Permission, Role
from apps.rbac.services import update_role_authorization
from apps.users.models import User


class RoleAuthorizationApiTests(TestCase):
    """角色授权接口返回内容和权限检查测试。"""

    def setUp(self):
        """准备只有角色授权权限的操作人。"""
        self.client = APIClient()

        self.system_directory = Page.objects.create(
            name="系统管理",
            code="authorization_system",
            page_type=Page.Type.DIRECTORY,
        )
        self.role_page = Page.objects.create(
            name="角色管理",
            code="authorization_role",
            parent=self.system_directory,
        )
        self.user_page = Page.objects.create(
            name="用户管理",
            code="authorization_user",
            parent=self.system_directory,
        )
        self.finance_page = Page.objects.create(
            name="财务管理",
            code="authorization_finance",
            parent=self.system_directory,
        )

        self.authorize_permission = Permission.objects.create(
            name="配置角色授权",
            code="roles.authorize",
            page=self.role_page,
        )
        self.role_view_permission = Permission.objects.create(
            name="查看角色",
            code="roles.view",
            page=self.role_page,
        )
        self.role_edit_permission = Permission.objects.create(
            name="修改角色",
            code="roles.edit",
            page=self.role_page,
        )
        self.user_view_permission = Permission.objects.create(
            name="查看用户",
            code="users.view",
            page=self.user_page,
        )
        self.finance_view_permission = Permission.objects.create(
            name="查看财务",
            code="finance.view",
            page=self.finance_page,
        )

        self.operator_role = Role.objects.create(
            name="授权管理员",
            code="authorization_admin",
        )
        self.operator_role.pages.add(
            self.system_directory,
            self.role_page,
            self.user_page,
        )
        self.operator_role.permissions.add(
            self.authorize_permission,
            self.role_view_permission,
        )

        self.operator = User.objects.create(
            username="AuthorizationAdmin",
            nickname="授权管理员",
            status=User.Status.ACTIVE,
            role=self.operator_role,
        )
        self.target_role = Role.objects.create(
            name="被授权角色",
            code="authorization_target",
        )
        self.target_role.pages.add(
            self.system_directory,
            self.user_page,
        )
        self.target_role.permissions.add(
            self.user_view_permission,
        )

        self.client.force_authenticate(self.operator)

    def test_non_root_only_receives_assignable_data(self):
        """普通管理员只取得自己可以分配的数据。"""
        response = self.client.get(
            f"/api/rbac/roles/{self.target_role.pk}/authorization/",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        data = response.data

        self.assertEqual(data["role_id"], self.target_role.pk)
        self.assertIn(self.user_page.pk, data["page_ids"])
        self.assertIn(
            self.user_view_permission.pk,
            data["permission_ids"],
        )

        available_page_ids = {
            child["id"]
            for root in data["available_pages"]
            for child in root["children"]
        }
        available_permission_codes = {
            permission["code"]
            for permission in data["available_permissions"]
        }

        self.assertIn(self.role_page.pk, available_page_ids)
        self.assertNotIn(self.user_page.pk, available_page_ids)
        self.assertNotIn(self.finance_page.pk, available_page_ids)
        self.assertIn(
            self.authorize_permission.code,
            available_permission_codes,
        )
        self.assertIn(
            self.role_view_permission.code,
            available_permission_codes,
        )
        self.assertNotIn(
            self.user_view_permission.code,
            available_permission_codes,
        )

        permission_data = next(
            permission
            for permission in data["available_permissions"]
            if permission["id"] == self.authorize_permission.pk
        )
        self.assertEqual(
            permission_data["page_id"],
            self.role_page.pk,
        )
        self.assertEqual(
            permission_data["page_name"],
            self.role_page.name,
        )

    def test_non_root_cannot_change_own_role(self):
        """普通管理员不能修改自己当前角色的授权。"""
        response = self.client.put(
            f"/api/rbac/roles/{self.operator_role.pk}/authorization/",
            {
                "page_ids": [],
                "permission_ids": [],
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            response.json()["message"],
            "不能修改自己当前角色的权限。",
        )
        self.assertIsNone(response.json()["data"])
        self.assertNotIn("errors", response.json())

        operation_log = OperationLog.objects.get(
            action="roles.authorize",
            result=OperationLog.Result.FAILED,
        )
        self.assertEqual(
            operation_log.failure_code,
            "cannot_change_own_role_authorization",
        )
        self.assertEqual(
            operation_log.target_id,
            str(self.operator_role.pk),
        )

    def test_non_root_cannot_assign_page_outside_own_scope(self):
        """普通管理员不能分配自己没有的页面。"""
        response = self.client.put(
            f"/api/rbac/roles/{self.target_role.pk}/authorization/",
            {
                "page_ids": [self.finance_page.pk],
                "permission_ids": [],
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            response.json()["message"],
            "不能分配自己没有的页面。",
        )

        operation_log = OperationLog.objects.get(
            action="roles.authorize",
            result=OperationLog.Result.FAILED,
        )
        self.assertEqual(
            operation_log.failure_code,
            "page_outside_assignable_scope",
        )
        self.assertEqual(
            operation_log.changes["attempted"]["page_ids"],
            [self.finance_page.pk],
        )

    def test_non_root_cannot_assign_permission_outside_own_scope(self):
        """普通管理员不能分配自己没有的操作权限。"""
        response = self.client.put(
            f"/api/rbac/roles/{self.target_role.pk}/authorization/",
            {
                "page_ids": [self.role_page.pk],
                "permission_ids": [
                    self.role_view_permission.pk,
                    self.role_edit_permission.pk,
                ],
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            response.json()["message"],
            "不能分配自己没有的操作权限。",
        )

    def test_non_root_can_assign_access_within_own_scope(self):
        """普通管理员可以分配自己已有的页面和权限。"""
        response = self.client.put(
            f"/api/rbac/roles/{self.target_role.pk}/authorization/",
            {
                "page_ids": [self.role_page.pk],
                "permission_ids": [
                    self.authorize_permission.pk,
                    self.role_view_permission.pk,
                ],
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.target_role.refresh_from_db()
        self.assertSetEqual(
            set(self.target_role.pages.values_list("id", flat=True)),
            {
                self.system_directory.pk,
                self.role_page.pk,
            },
        )
        self.assertSetEqual(
            set(
                self.target_role.permissions.values_list(
                    "id",
                    flat=True,
                )
            ),
            {
                self.authorize_permission.pk,
                self.role_view_permission.pk,
            },
        )

        operation_log = OperationLog.objects.get(
            action="roles.authorize",
            target_id=str(self.target_role.pk),
        )
        self.assertEqual(
            {
                item["code"]
                for item in operation_log.changes["pages"]["added"]
            },
            {self.role_page.code},
        )
        self.assertEqual(
            {
                item["code"]
                for item in operation_log.changes["pages"]["removed"]
            },
            {self.user_page.code},
        )
        self.assertEqual(
            {
                item["code"]
                for item in operation_log.changes[
                    "permissions"
                ]["added"]
            },
            {
                self.authorize_permission.code,
                self.role_view_permission.code,
            },
        )
        self.assertEqual(
            {
                item["code"]
                for item in operation_log.changes[
                    "permissions"
                ]["removed"]
            },
            {self.user_view_permission.code},
        )

    @patch(
        "apps.rbac.services.role_authorization_service."
        "create_operation_log",
        side_effect=RuntimeError("日志写入失败"),
    )
    def test_authorization_rolls_back_when_log_fails(
        self,
        mocked_create_log,
    ):
        """日志失败时角色授权替换不能提交。"""
        old_page_ids = set(
            self.target_role.pages.values_list("id", flat=True)
        )
        old_permission_ids = set(
            self.target_role.permissions.values_list("id", flat=True)
        )

        with self.assertRaises(RuntimeError):
            update_role_authorization(
                role_id=self.target_role.pk,
                page_ids=[self.role_page.pk],
                permission_ids=[
                    self.authorize_permission.pk,
                    self.role_view_permission.pk,
                ],
                operator=self.operator,
                audit_context={},
            )

        self.assertSetEqual(
            set(self.target_role.pages.values_list("id", flat=True)),
            old_page_ids,
        )
        self.assertSetEqual(
            set(
                self.target_role.permissions.values_list(
                    "id",
                    flat=True,
                )
            ),
            old_permission_ids,
        )
        self.assertFalse(OperationLog.objects.exists())
        mocked_create_log.assert_called_once()

    def test_page_requires_its_view_permission(self):
        """页面授权必须同时包含对应的查看权限。"""
        response = self.client.put(
            f"/api/rbac/roles/{self.target_role.pk}/authorization/",
            {
                "page_ids": [self.role_page.pk],
                "permission_ids": [
                    self.authorize_permission.pk,
                ],
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            response.json()["message"],
            "页面访问必须包含对应的查看权限。",
        )
        self.assertEqual(
            response.json()["errors"]["code"],
            "page_view_permission_required",
        )
        self.assertEqual(
            response.json()["errors"]["message"],
            f"请先选择页面的查看权限：[{self.role_page.pk}]。",
        )

        operation_log = OperationLog.objects.get(
            action="roles.authorize",
            result=OperationLog.Result.FAILED,
        )
        self.assertEqual(
            operation_log.failure_code,
            "page_view_permission_required",
        )

    def test_missing_role_does_not_create_failed_log(self):
        """目标角色不存在时不记录普通不存在失败。"""
        response = self.client.put(
            "/api/rbac/roles/999999/authorization/",
            {
                "page_ids": [],
                "permission_ids": [],
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(OperationLog.objects.exists())

    def test_root_can_assign_all_access(self):
        """根管理员不受可分配范围限制。"""
        root_user = User.objects.create(
            username="AuthorizationRoot",
            nickname="根管理员",
            status=User.Status.ACTIVE,
            is_root=True,
        )
        self.client.force_authenticate(root_user)

        response = self.client.put(
            f"/api/rbac/roles/{self.target_role.pk}/authorization/",
            {
                "page_ids": [self.finance_page.pk],
                "permission_ids": [
                    self.finance_view_permission.pk,
                ],
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

    def test_unchanged_authorization_does_not_create_log(self):
        """重复保存相同授权时不应产生操作日志。"""
        root_user = User.objects.create(
            username="NoChangeAuthRoot",
            nickname="无变化授权根管理员",
            status=User.Status.ACTIVE,
            is_root=True,
        )
        self.client.force_authenticate(root_user)

        response = self.client.put(
            f"/api/rbac/roles/{self.target_role.pk}/authorization/",
            {
                "page_ids": [self.user_page.pk],
                "permission_ids": [self.user_view_permission.pk],
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(OperationLog.objects.exists())
