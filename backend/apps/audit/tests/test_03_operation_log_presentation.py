"""
-*- coding: utf-8 -*-
@File  : test_03_operation_log_presentation.py
@Author: 61ackPink
@Time  : 2026/11/11
@Desc  : 操作日志前端展示结构测试
"""

from django.test import SimpleTestCase

from apps.audit.models import OperationLog
from apps.audit.services import (
    build_operation_log_presentation,
    get_operation_log_module_name,
)


class OperationLogPresentationTests(SimpleTestCase):
    """结构化展示数据生成规则测试。"""

    def test_changed_log_returns_semantic_parts(self):
        """修改日志应拆分操作人、对象和字段前后值。"""
        operation_log = OperationLog(
            operator_id_snapshot="1",
            operator_username="admin",
            operator_nickname="管理员",
            operator_role_name="超级管理员",
            action="roles.update",
            action_name="修改角色",
            target_type="role",
            target_id="5",
            target_name="运营人员",
            result=OperationLog.Result.SUCCESS,
            changes={
                "name": {"before": "访客", "after": "运营人员"},
                "is_active": {"before": True, "after": False},
            },
        )

        presentation = build_operation_log_presentation(operation_log)

        self.assertEqual(presentation["template"], "audit.operation.changed")
        self.assertEqual(presentation["operator"]["display_name"], "管理员")
        self.assertEqual(presentation["target"]["name"], "运营人员")
        self.assertEqual(
            presentation["changes"][0],
            {
                "field": "name",
                "label": "名称",
                "before": {"value": "访客", "label": "访客"},
                "after": {"value": "运营人员", "label": "运营人员"},
            },
        )
        self.assertEqual(
            presentation["changes"][1]["after"],
            {"value": False, "label": "否"},
        )
        self.assertIsNone(presentation["failure"])

    def test_failed_log_returns_failure_structure(self):
        """失败日志应返回失败模板和原因结构。"""
        operation_log = OperationLog(
            operator_username="admin",
            action="permissions.delete",
            action_name="删除操作权限",
            target_type="permission",
            target_id="17",
            target_name="查看用户",
            result=OperationLog.Result.FAILED,
            failure_code="system_permission_delete_protected",
            failure_message="系统权限不能删除。",
            changes={"attempted": {}},
        )

        presentation = build_operation_log_presentation(operation_log)

        self.assertEqual(presentation["template"], "audit.operation.failed")
        self.assertEqual(presentation["operator"]["display_name"], "admin")
        self.assertEqual(
            presentation["changes"],
            [
                {
                    "field": "attempted",
                    "label": "尝试提交的数据",
                    "value": {},
                },
            ],
        )
        self.assertEqual(
            presentation["failure"],
            {
                "code": "system_permission_delete_protected",
                "message": "系统权限不能删除。",
            },
        )

    def test_module_name_uses_target_business_name(self):
        """RBAC 日志应根据操作对象返回具体业务模块名称。"""
        operation_log = OperationLog(
            module="rbac",
            target_type="page",
        )

        self.assertEqual(
            get_operation_log_module_name(operation_log),
            "页面管理",
        )

    def test_module_name_falls_back_to_technical_module(self):
        """未知业务模块应保留技术模块编码作为兜底。"""
        operation_log = OperationLog(
            module="unknown_module",
            target_type="unknown_item",
        )

        self.assertEqual(
            get_operation_log_module_name(operation_log),
            "unknown_module",
        )
