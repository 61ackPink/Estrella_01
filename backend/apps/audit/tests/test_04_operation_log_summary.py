"""
-*- coding: utf-8 -*-
@File  : test_04_operation_log_summary.py
@Author: 61ackPink
@Time  : 2026/11/17
@Desc  : 操作日志中文摘要生成规则测试
"""

from unittest.mock import patch

from django.test import SimpleTestCase, TestCase

from apps.audit.config import ACTION_SUMMARY_RULES
from apps.audit.models import OperationLog
from apps.audit.services import (
    build_operation_log_presentation,
    build_operation_log_summary,
    create_operation_log,
)


class OperationLogSummaryRuleTests(SimpleTestCase):
    """不同业务动作应生成可直接展示的中文摘要。"""

    def build_summary(
        self,
        action,
        action_name,
        target_name="",
        changes=None,
        result=OperationLog.Result.SUCCESS,
    ):
        """使用默认参数调用摘要生成器。"""
        return build_operation_log_summary(
            action=action,
            action_name=action_name,
            target_name=target_name,
            changes=changes,
            result=result,
        )

    def test_create_upload_and_delete_summaries(self):
        """新增、上传和删除应使用业务动词及方头括号对象名。"""
        cases = [
            (
                "integration_connections.create",
                "新增第三方连接",
                "元仓测试账号",
                "新增了第三方连接【元仓测试账号】",
            ),
            (
                "pages.create",
                "创建页面",
                "用户管理",
                "新增了页面【用户管理】",
            ),
            (
                "roles.delete",
                "删除角色",
                "管理员",
                "删除了角色【管理员】",
            ),
            (
                "assets.upload",
                "上传图片资源",
                "12.png",
                "上传了图片资源【12.png】",
            ),
            (
                "assets.delete",
                "删除图片资源",
                "12.png",
                "删除了图片资源【12.png】",
            ),
        ]

        for action, action_name, target_name, expected in cases:
            with self.subTest(action=action):
                self.assertEqual(
                    self.build_summary(action, action_name, target_name),
                    expected,
                )

    def test_warehouse_sync_summary(self):
        """同步摘要应包含连接名称，失败原因由日志字段单独保存。"""
        cases = [
            (OperationLog.Result.SUCCESS, "同步了连接【元仓测试账号】的仓库清单"),
            (OperationLog.Result.FAILED, "同步连接【元仓测试账号】的仓库清单"),
        ]
        for result, expected in cases:
            with self.subTest(result=result):
                self.assertEqual(
                    self.build_summary(
                        "warehouse.sync_catalog",
                        "同步仓库清单",
                        "元仓测试账号",
                        result=result,
                    ),
                    expected,
                )

    def test_update_summary_shows_before_and_after(self):
        """修改操作应明确展示首项字段修改前后的内容。"""
        self.assertEqual(
            self.build_summary(
                "pages.update",
                "修改页面",
                "页面管理",
                {
                    "name": {
                        "before": "页面管理1",
                        "after": "页面管理",
                    },
                },
            ),
            "将名称【页面管理1】修改为【页面管理】",
        )
        self.assertEqual(
            self.build_summary(
                "users.update",
                "修改用户",
                "test-001",
                {
                    "status": {
                        "before": "active",
                        "after": "disabled",
                    },
                },
            ),
            "将状态【正常】修改为【停用】",
        )

    def test_multiple_changes_only_expand_first_change(self):
        """多字段修改只完整展示首项并概括剩余数量。"""
        summary = self.build_summary(
            "roles.update",
            "修改角色",
            "管理员",
            {
                "name": {"before": "旧名称", "after": "新名称"},
                "description": {"before": "旧说明", "after": "新说明"},
                "is_active": {"before": True, "after": False},
            },
        )

        self.assertEqual(
            summary,
            "将名称【旧名称】修改为【新名称】，另有 2 项变更",
        )

    def test_avatar_summaries_use_business_semantics(self):
        """头像首次上传、替换和清除应使用专用摘要。"""
        cases = [
            (False, True, "uploaded", "上传了头像"),
            (True, True, "replaced", "更换了头像"),
            (True, False, "cleared", "清除了头像"),
        ]

        for before, after, operation, expected in cases:
            with self.subTest(operation=operation):
                self.assertEqual(
                    self.build_summary(
                        "users.profile_update",
                        "修改个人资料",
                        "test-001",
                        {
                            "avatar": {
                                "before": before,
                                "after": after,
                                "operation": operation,
                            },
                        },
                    ),
                    expected,
                )

    def test_login_logout_review_and_authorization_summaries(self):
        """登录、登出、审核和授权应使用对应业务语义。"""
        self.assertEqual(
            self.build_summary("users.login", "用户登录", "test-001"),
            "用户【test-001】登录了系统",
        )
        self.assertEqual(
            self.build_summary(
                "users.logout_all",
                "退出全部登录状态",
                "test-001",
            ),
            "用户【test-001】退出了全部登录状态",
        )
        self.assertEqual(
            self.build_summary(
                "users.review",
                "审核用户",
                "test-001",
                {"status": {"before": "pending_review", "after": "active"}},
            ),
            "审核通过了用户【test-001】的注册申请",
        )
        self.assertEqual(
            self.build_summary(
                "roles.authorize",
                "配置角色授权",
                "管理员",
            ),
            "配置了角色【管理员】的页面和操作权限",
        )

    def test_failed_summary_and_failure_message_are_separate(self):
        """失败摘要只描述尝试操作，失败原因由独立字段承载。"""
        summary = self.build_summary(
            "roles.delete",
            "删除角色",
            "管理员",
            result=OperationLog.Result.FAILED,
        )

        self.assertEqual(summary, "删除角色【管理员】")

    def test_action_template_can_be_customized_from_config(self):
        """修改动作配置后，摘要生成器应使用新的展示文案。"""
        with patch.dict(
            ACTION_SUMMARY_RULES,
            {
                "pages.create": {
                    "template": "建立了新页面{target}",
                },
            },
        ):
            summary = self.build_summary(
                "pages.create",
                "创建页面",
                "用户管理",
            )

        self.assertEqual(summary, "建立了新页面【用户管理】")


class OperationLogSummaryPersistenceTests(TestCase):
    """摘要应在操作发生时生成并持久化。"""

    def test_summary_and_structured_changes_are_saved_together(self):
        """日志应同时保存自然语言摘要和原始结构化变化。"""
        operation_log = create_operation_log(
            operator=None,
            module="rbac",
            action="roles.update",
            action_name="修改角色",
            target_type="role",
            target_id=1,
            target_name="旧角色名称",
            changes={
                "name": {
                    "before": "旧角色名称",
                    "after": "新角色名称",
                },
            },
        )

        operation_log.target_name = "后来修改的名称"
        presentation = build_operation_log_presentation(operation_log)

        self.assertEqual(
            operation_log.summary,
            "将名称【旧角色名称】修改为【新角色名称】",
        )
        self.assertEqual(
            presentation["changes"][0]["after"],
            {"value": "新角色名称", "label": "新角色名称"},
        )

    def test_failed_log_keeps_reason_outside_summary(self):
        """失败原因应写入 failure_message，不拼接到摘要。"""
        operation_log = create_operation_log(
            operator=None,
            module="rbac",
            action="roles.delete",
            action_name="删除角色",
            target_type="role",
            target_id=1,
            target_name="管理员",
            result=OperationLog.Result.FAILED,
            failure_code="role_in_use",
            failure_message="该角色正在被用户使用，不能删除。",
        )

        self.assertEqual(operation_log.summary, "删除角色【管理员】")
        self.assertEqual(
            operation_log.failure_message,
            "该角色正在被用户使用，不能删除。",
        )
