"""
-*- coding: utf-8 -*-
@File  : test_02_operation_log_api.py
@Author: 61ackPink
@Time  : 2026/11/11
@Desc  : 操作日志查询接口测试
"""

from uuid import UUID, uuid4

from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.audit.models import OperationLog
from apps.rbac.models import Page, Permission, Role
from apps.users.models import User


class OperationLogApiTests(TestCase):
    """操作日志列表、详情和权限测试。"""

    def setUp(self):
        """准备查看权限、用户和日志。"""
        self.client = APIClient()
        page = Page.objects.create(
            name="操作日志",
            code="test_system_audit",
        )
        view_permission = Permission.objects.create(
            name="查看操作日志",
            code="audit_logs.view",
            page=page,
        )
        role = Role.objects.create(
            name="审计员",
            code="audit_viewer",
        )
        role.permissions.add(view_permission)

        self.viewer = User.objects.create(
            username="AuditViewer",
            nickname="审计员",
            status=User.Status.ACTIVE,
            role=role,
        )
        self.target_user = User.objects.create(
            username="TargetUser",
            nickname="目标用户",
            status=User.Status.ACTIVE,
        )
        self.other_user = User.objects.create(
            username="OtherUser",
            nickname="其他用户",
            status=User.Status.ACTIVE,
            avatar="users/avatars/other-user.png",
        )
        self.batch_id = uuid4()

        self.target_log = OperationLog.objects.create(
            operator=self.other_user,
            operator_id_snapshot=str(self.other_user.pk),
            operator_username=self.other_user.username,
            operator_nickname=self.other_user.nickname,
            module="users",
            action="users.update",
            action_name="修改用户",
            target_type="user",
            target_id=str(self.target_user.pk),
            target_name=self.target_user.username,
            summary="修改目标用户。",
            batch_id=self.batch_id,
            changes={
                "status": {
                    "before": "pending",
                    "after": "disabled",
                },
            },
        )
        self.operator_log = OperationLog.objects.create(
            operator=self.target_user,
            operator_id_snapshot=str(self.target_user.pk),
            operator_username=self.target_user.username,
            operator_nickname=self.target_user.nickname,
            module="rbac",
            action="roles.create",
            action_name="创建角色",
            target_type="role",
            target_id="8",
            target_name="测试角色",
            summary="创建测试角色。",
        )

        self.client.force_authenticate(self.viewer)

    def test_related_user_query_returns_both_relations_once(self):
        """用户相关查询应合并被操作和执行操作日志。"""
        response = self.client.get(
            "/api/audit/logs/",
            {
                "related_user_id": self.target_user.pk,
            },
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        result_ids = {
            item["id"]
            for item in response.data["results"]
        }
        self.assertSetEqual(
            result_ids,
            {
                self.target_log.pk,
                self.operator_log.pk,
            },
        )

    def test_relation_filter_can_only_return_target_logs(self):
        """被操作筛选只返回用户作为目标的日志。"""
        response = self.client.get(
            "/api/audit/logs/",
            {
                "related_user_id": self.target_user.pk,
                "relation": "target",
            },
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(
            response.data["results"][0]["id"],
            self.target_log.pk,
        )

    def test_list_omits_changes_and_detail_returns_changes(self):
        """列表只返回摘要，详情才返回字段变化。"""
        list_response = self.client.get("/api/audit/logs/")
        detail_response = self.client.get(
            f"/api/audit/logs/{self.target_log.pk}/",
        )

        self.assertNotIn(
            "changes",
            list_response.data["results"][0],
        )
        self.assertEqual(
            detail_response.data["changes"],
            self.target_log.changes,
        )
        self.assertEqual(
            detail_response.data["operator_avatar"],
            "/media/users/avatars/other-user.png",
        )
        self.assertEqual(
            detail_response.data["module_name"],
            "用户管理",
        )
        self.assertEqual(
            UUID(detail_response.data["batch_id"]),
            self.batch_id,
        )

    def test_batch_id_filter_returns_only_matching_logs(self):
        """批次编号筛选只返回同一次批量操作的单项日志。"""
        response = self.client.get(
            "/api/audit/logs/",
            {
                "batch_id": str(self.batch_id),
            },
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(
            response.data["results"][0]["id"],
            self.target_log.pk,
        )
        self.assertEqual(
            UUID(response.data["results"][0]["batch_id"]),
            self.batch_id,
        )

    def test_unbatched_log_returns_null_batch_id(self):
        """历史单项日志没有批次编号时应明确返回空值。"""
        response = self.client.get(
            f"/api/audit/logs/{self.operator_log.pk}/",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIsNone(response.data["batch_id"])

    def test_default_list_keeps_batch_items_as_individual_logs(self):
        """不传折叠参数时应保持原来的单项日志接口契约。"""
        OperationLog.objects.create(
            operator=self.other_user,
            operator_id_snapshot=str(self.other_user.pk),
            operator_username=self.other_user.username,
            operator_nickname=self.other_user.nickname,
            module="users",
            action="users.update",
            action_name="修改用户",
            target_type="user",
            target_id="99",
            target_name="另一个用户",
            summary="修改另一个用户。",
            batch_id=self.batch_id,
        )

        response = self.client.get("/api/audit/logs/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 3)
        self.assertTrue(
            all(
                "record_type" not in item
                for item in response.data["results"]
            )
        )

    def test_collapsed_list_returns_batch_summary_and_single_log(self):
        """折叠列表应保留普通日志并汇总同组批次明细。"""
        OperationLog.objects.create(
            operator=self.other_user,
            operator_id_snapshot=str(self.other_user.pk),
            operator_username=self.other_user.username,
            operator_nickname=self.other_user.nickname,
            module="users",
            action="users.update",
            action_name="修改用户",
            target_type="user",
            target_id="99",
            target_name="另一个用户",
            summary="修改另一个用户失败。",
            result=OperationLog.Result.FAILED,
            failure_code="user_update_failed",
            failure_message="修改失败。",
            batch_id=self.batch_id,
        )

        response = self.client.get(
            "/api/audit/logs/",
            {
                "collapse_batches": "true",
                "page_size": 1,
            },
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        # 原始日志共有三条，但分页总数应按一个批次加一个单项计算。
        self.assertEqual(response.data["count"], 2)
        self.assertEqual(response.data["total_pages"], 2)
        batch_summary = response.data["results"][0]
        self.assertEqual(batch_summary["record_type"], "batch")
        self.assertTrue(batch_summary["record_key"].startswith("batch:"))
        self.assertEqual(UUID(batch_summary["batch_id"]), self.batch_id)
        self.assertEqual(batch_summary["total_count"], 2)
        self.assertEqual(batch_summary["success_count"], 1)
        self.assertEqual(batch_summary["failed_count"], 1)
        self.assertEqual(batch_summary["batch_result"], "partial")
        self.assertEqual(
            batch_summary["summary"],
            "批量修改用户：共 2 项，成功 1 项，失败 1 项",
        )
        self.assertEqual(batch_summary["created_at"], batch_summary["finished_at"])

        second_page = self.client.get(
            "/api/audit/logs/",
            {
                "collapse_batches": "true",
                "page_size": 1,
                "page": 2,
            },
        )
        single_log = second_page.data["results"][0]
        self.assertEqual(single_log["record_type"], "single")
        self.assertEqual(single_log["id"], self.operator_log.pk)
        self.assertEqual(
            single_log["record_key"],
            f"single:{self.operator_log.pk}",
        )

    def test_collapsed_list_separates_reused_batch_id_by_action(self):
        """同一批次编号下不同业务动作不能被误合并。"""
        OperationLog.objects.create(
            operator=self.other_user,
            operator_id_snapshot=str(self.other_user.pk),
            operator_username=self.other_user.username,
            operator_nickname=self.other_user.nickname,
            module="users",
            action="users.delete",
            action_name="删除用户",
            target_type="user",
            target_id="99",
            target_name="另一个用户",
            summary="删除另一个用户。",
            batch_id=self.batch_id,
        )

        response = self.client.get(
            "/api/audit/logs/",
            {
                "collapse_batches": "true",
            },
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 3)
        batch_actions = {
            item["action"]
            for item in response.data["results"]
            if item["record_type"] == "batch"
        }
        self.assertSetEqual(
            batch_actions,
            {
                "users.update",
                "users.delete",
            },
        )

    def test_batch_id_filter_rejects_non_v4_uuid(self):
        """查询批次明细时不能使用其他版本的 UUID。"""
        response = self.client.get(
            "/api/audit/logs/",
            {
                "batch_id": "12345678-1234-1234-1234-123456789abc",
            },
        )
        payload = response.json()

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            payload["errors"]["batch_id"][0],
            "批次编号必须是 UUID v4。",
        )

    def test_deleted_operator_returns_null_avatar(self):
        """操作人已经删除时头像应返回空值。"""
        self.other_user.delete()

        response = self.client.get(
            f"/api/audit/logs/{self.target_log.pk}/",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIsNone(response.data["operator_avatar"])

    def test_list_returns_structured_presentation(self):
        """列表应返回可供前端语义化展示的结构。"""
        response = self.client.get(
            "/api/audit/logs/",
            {
                "target_type": "user",
                "target_id": self.target_user.pk,
            },
        )

        presentation = response.data["results"][0]["presentation"]
        self.assertEqual(
            presentation["template"],
            "audit.operation.changed",
        )
        self.assertEqual(
            presentation["operator"]["display_name"],
            "其他用户",
        )
        self.assertEqual(presentation["target"]["name"], "TargetUser")
        self.assertEqual(
            presentation["changes"][0]["before"],
            {"value": "pending", "label": "待审核"},
        )

    def test_failed_log_presentation_contains_failure_reason(self):
        """失败日志展示结构应包含失败原因。"""
        failed_log = OperationLog.objects.create(
            operator=self.viewer,
            operator_id_snapshot=str(self.viewer.pk),
            operator_username=self.viewer.username,
            operator_nickname=self.viewer.nickname,
            module="rbac",
            action="permissions.delete",
            action_name="删除操作权限",
            target_type="permission",
            target_id="17",
            target_name="查看用户",
            summary="删除操作权限 查看用户 失败。",
            result=OperationLog.Result.FAILED,
            failure_code="system_permission_delete_protected",
            failure_message="系统权限不能删除。",
        )

        response = self.client.get(
            f"/api/audit/logs/{failed_log.pk}/",
        )

        presentation = response.data["presentation"]
        self.assertEqual(presentation["template"], "audit.operation.failed")
        self.assertEqual(presentation["operator"]["display_name"], "审计员")
        self.assertEqual(
            presentation["failure"],
            {
                "code": "system_permission_delete_protected",
                "message": "系统权限不能删除。",
            },
        )

    def test_user_without_permission_is_forbidden(self):
        """没有查看权限的用户不能读取操作日志。"""
        unauthorized_user = User.objects.create(
            username="NoAuditAccess",
            nickname="无审计权限",
            status=User.Status.ACTIVE,
        )
        self.client.force_authenticate(unauthorized_user)

        response = self.client.get("/api/audit/logs/")

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )
