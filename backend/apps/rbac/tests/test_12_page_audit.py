"""
-*- coding: utf-8 -*-
@File  : test_12_page_audit.py
@Author: 61ackPink
@Time  : 2026/11/11
@Desc  : 页面管理操作日志测试
"""

from unittest.mock import patch

from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.audit.models import OperationLog
from apps.rbac.models import Page
from apps.rbac.services import (
    create_page,
    delete_page,
    update_page,
)
from apps.users.models import User


class PageAuditTests(TestCase):
    """页面创建、修改和删除操作日志测试。"""

    def setUp(self):
        """创建根管理员和两个目录。"""
        self.client = APIClient()
        self.operator = User.objects.create(
            username="PageAuditRoot",
            nickname="页面审计根管理员",
            status=User.Status.ACTIVE,
            is_root=True,
        )
        self.old_parent = Page.objects.create(
            name="旧目录",
            code="audit_old_directory",
            page_type=Page.Type.DIRECTORY,
        )
        self.new_parent = Page.objects.create(
            name="新目录",
            code="audit_new_directory",
            page_type=Page.Type.DIRECTORY,
        )
        self.client.force_authenticate(self.operator)

    def test_create_page_creates_log(self):
        """创建页面时应记录页面和上级目录快照。"""
        response = self.client.post(
            "/api/rbac/pages/",
            {
                "name": "库存管理",
                "code": "audit_inventory",
                "parent_id": self.old_parent.pk,
                "route_path": "/inventory",
                "component_key": "inventory-management",
            },
            format="json",
            REMOTE_ADDR="127.0.0.6",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        page = Page.objects.get(code="audit_inventory")
        operation_log = OperationLog.objects.get(
            action="pages.create",
        )
        self.assertEqual(operation_log.target_id, str(page.pk))
        self.assertEqual(
            operation_log.changes["page"]["after"]["parent"]["code"],
            self.old_parent.code,
        )
        self.assertEqual(operation_log.ip_address, "127.0.0.6")

    def test_update_page_records_changed_fields(self):
        """修改页面时应记录配置和父目录变化。"""
        page = Page.objects.create(
            name="旧页面",
            code="audit_update_page",
            parent=self.old_parent,
            route_path="/old-page",
            component_key="old-page",
        )

        response = self.client.patch(
            f"/api/rbac/pages/{page.pk}/",
            {
                "name": "新页面",
                "parent_id": self.new_parent.pk,
                "route_path": "/new-page",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        operation_log = OperationLog.objects.get(
            action="pages.update",
        )
        self.assertEqual(
            operation_log.changes["name"],
            {
                "before": "旧页面",
                "after": "新页面",
            },
        )
        self.assertEqual(
            operation_log.changes["parent"]["before"]["code"],
            self.old_parent.code,
        )
        self.assertEqual(
            operation_log.changes["parent"]["after"]["code"],
            self.new_parent.code,
        )

    def test_delete_page_keeps_snapshot(self):
        """删除页面后仍应保留页面配置快照。"""
        page = Page.objects.create(
            name="待删除页面",
            code="audit_delete_page",
            parent=self.old_parent,
            component_key="delete-page",
        )
        page_id = page.pk

        response = self.client.delete(
            f"/api/rbac/pages/{page_id}/",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(Page.objects.filter(pk=page_id).exists())
        operation_log = OperationLog.objects.get(
            action="pages.delete",
        )
        self.assertEqual(operation_log.target_id, str(page_id))
        self.assertEqual(
            operation_log.changes["page"]["before"]["code"],
            "audit_delete_page",
        )

    @patch(
        "apps.rbac.services.page_service.create_operation_log",
        side_effect=RuntimeError("日志写入失败"),
    )
    def test_create_rolls_back_when_log_fails(
        self,
        mocked_create_log,
    ):
        """日志失败时不能创建页面。"""
        with self.assertRaises(RuntimeError):
            create_page(
                name="回滚创建目录",
                code="audit_rollback_create",
                page_type=Page.Type.DIRECTORY,
                operator=self.operator,
            )

        self.assertFalse(
            Page.objects.filter(code="audit_rollback_create").exists(),
        )
        mocked_create_log.assert_called_once()

    @patch(
        "apps.rbac.services.page_service.create_operation_log",
        side_effect=RuntimeError("日志写入失败"),
    )
    def test_update_rolls_back_when_log_fails(
        self,
        mocked_create_log,
    ):
        """日志失败时不能修改页面。"""
        page = Page.objects.create(
            name="回滚修改页面",
            code="audit_rollback_update",
            component_key="rollback-update",
        )

        with self.assertRaises(RuntimeError):
            update_page(
                page_id=page.pk,
                name="不应保存的新名称",
                operator=self.operator,
            )

        page.refresh_from_db()
        self.assertEqual(page.name, "回滚修改页面")
        mocked_create_log.assert_called_once()

    @patch(
        "apps.rbac.services.page_service.create_operation_log",
        side_effect=RuntimeError("日志写入失败"),
    )
    def test_delete_rolls_back_when_log_fails(
        self,
        mocked_create_log,
    ):
        """日志失败时不能删除页面。"""
        page = Page.objects.create(
            name="回滚删除页面",
            code="audit_rollback_delete",
            component_key="rollback-delete",
        )
        page_id = page.pk

        with self.assertRaises(RuntimeError):
            delete_page(
                page_id=page_id,
                operator=self.operator,
            )

        self.assertTrue(Page.objects.filter(pk=page_id).exists())
        mocked_create_log.assert_called_once()
