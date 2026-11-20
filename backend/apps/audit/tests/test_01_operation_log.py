"""
-*- coding: utf-8 -*-
@File  : test_01_operation_log.py
@Author: 61ackPink
@Time  : 2026/11/11
@Desc  : 操作日志模型和写入服务测试
"""

from uuid import UUID, uuid4

from django.test import RequestFactory, TestCase

from apps.audit.models import OperationLog
from apps.audit.services import (
    build_audit_context,
    create_operation_log,
)
from apps.rbac.models import Role
from apps.users.models import User


class OperationLogTests(TestCase):
    """操作日志模型和写入服务测试。"""

    def setUp(self):
        """准备操作人和请求。"""
        role = Role.objects.create(
            name="系统管理员",
            code="audit_admin",
        )
        self.operator = User.objects.create(
            username="AuditAdmin",
            nickname="审计管理员",
            status=User.Status.ACTIVE,
            role=role,
        )

    def test_create_log_saves_operator_and_target_snapshots(self):
        """写入日志时应保存操作人和目标快照。"""
        operation_log = create_operation_log(
            operator=self.operator,
            module="users",
            action="users.update",
            action_name="修改用户",
            target_type="user",
            target_id=12,
            target_name="test-001",
            changes={
                "status": {
                    "before": "active",
                    "after": "disabled",
                },
            },
        )

        self.assertEqual(
            operation_log.operator_id_snapshot,
            str(self.operator.pk),
        )
        self.assertEqual(
            operation_log.operator_username,
            self.operator.username,
        )
        self.assertEqual(
            operation_log.operator_role_name,
            "系统管理员",
        )
        self.assertEqual(operation_log.target_type, "user")
        self.assertEqual(operation_log.target_id, "12")
        self.assertEqual(
            operation_log.summary,
            "将状态【正常】修改为【停用】",
        )
        self.assertEqual(
            operation_log.result,
            OperationLog.Result.SUCCESS,
        )

    def test_sensitive_change_values_are_hidden(self):
        """敏感字段不能以明文写入操作日志。"""
        operation_log = create_operation_log(
            operator=self.operator,
            module="warehouses",
            action="credentials.update",
            action_name="修改接口凭证",
            changes={
                "api_key": {
                    "before": "old-key",
                    "after": "new-key",
                },
                "client_secret": "secret-value",
                "name": {
                    "before": "旧凭证",
                    "after": "新凭证",
                },
                "token_version": {
                    "before": 1,
                    "after": 2,
                },
            },
        )

        self.assertEqual(
            operation_log.changes["api_key"],
            "***",
        )
        self.assertEqual(
            operation_log.changes["client_secret"],
            "***",
        )
        self.assertEqual(
            operation_log.changes["name"]["after"],
            "新凭证",
        )
        self.assertEqual(
            operation_log.changes["token_version"],
            {
                "before": 1,
                "after": 2,
            },
        )

    def test_deleted_operator_keeps_snapshot(self):
        """删除操作人后仍应保留操作人快照。"""
        operation_log = create_operation_log(
            operator=self.operator,
            module="users",
            action="users.update",
            action_name="修改用户",
        )
        username = self.operator.username

        self.operator.delete()
        operation_log.refresh_from_db()

        self.assertIsNone(operation_log.operator_id)
        self.assertEqual(
            operation_log.operator_username,
            username,
        )

    def test_build_context_uses_safe_request_metadata(self):
        """请求上下文不应保存查询参数或伪造的转发地址。"""
        batch_id = uuid4()
        request = RequestFactory().patch(
            "/api/users/12/?token=secret",
            HTTP_X_FORWARDED_FOR="203.0.113.10",
            HTTP_X_REQUEST_ID="request-001",
            HTTP_X_BATCH_ID=str(batch_id).upper(),
            REMOTE_ADDR="127.0.0.1",
        )

        context = build_audit_context(request)

        self.assertEqual(context["ip_address"], "127.0.0.1")
        self.assertEqual(context["request_method"], "PATCH")
        self.assertEqual(context["request_path"], "/api/users/12/")
        self.assertEqual(context["request_id"], "request-001")
        self.assertEqual(context["batch_id"], str(batch_id))

    def test_create_log_saves_batch_id_from_audit_context(self):
        """同一批请求的日志应保存前端传入的批次编号。"""
        batch_id = uuid4()
        request = RequestFactory().post(
            "/api/assets/images/",
            HTTP_X_BATCH_ID=str(batch_id),
        )

        operation_log = create_operation_log(
            operator=self.operator,
            module="assets",
            action="assets.upload",
            action_name="上传图片资源",
            audit_context=build_audit_context(request),
        )
        operation_log.refresh_from_db()

        self.assertEqual(operation_log.batch_id, batch_id)
        self.assertIsInstance(operation_log.batch_id, UUID)

    def test_invalid_batch_id_is_not_saved(self):
        """伪造或非 UUID v4 请求头不能污染批次分组。"""
        invalid_values = [
            "not-a-uuid",
            str(UUID("12345678-1234-1234-1234-123456789abc")),
            uuid4().hex,
        ]

        for value in invalid_values:
            with self.subTest(value=value):
                request = RequestFactory().post(
                    "/api/assets/images/",
                    HTTP_X_BATCH_ID=value,
                )

                context = build_audit_context(request)

                self.assertIsNone(context["batch_id"])
