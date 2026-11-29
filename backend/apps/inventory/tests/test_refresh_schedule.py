"""
-*- coding: utf-8 -*-
@File  : test_refresh_schedule.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 检查仓库刷新计划、重试和执行状态
"""

from datetime import timedelta
from io import StringIO
from unittest.mock import Mock, patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.audit.models import OperationLog
from apps.overseas_warehouse.providers.contracts.errors import ERPConnectionError
from apps.inventory.models import InventoryRefreshSchedule, InventoryStockSnapshot
from apps.overseas_warehouse.models import (
    InventoryConnection,
    InventoryProvider,
    InventoryStockSource,
)
from apps.inventory.services.refresh_schedule import run_refresh_schedule
from apps.rbac.models import Permission, Role


class RefreshScheduleTests(APITestCase):
    def setUp(self):
        provider = InventoryProvider.objects.create(code="yuancang", name="元仓")
        connection = InventoryConnection.objects.create(
            provider=provider, code="main", name="主账号", adapter="yuancang",
            credential_profile="default",
        )
        self.source = InventoryStockSource.objects.create(connection=connection, warehouse_code="WH-1")
        self.url = f"/api/inventory/stock-source-settings/{self.source.pk}/refresh-schedule/"
        self.adapter = Mock(account_fingerprint="test-account")
        self.adapter.read_warehouse_stock.return_value = ()
        adapter_patch = patch("apps.inventory.services.stock_refresh.get_adapter", return_value=self.adapter)
        adapter_patch.start()
        self.addCleanup(adapter_patch.stop)

    def execute(self, *arguments):
        output = StringIO()
        call_command("run_inventory_refresh_schedules", *arguments, stdout=output)
        return output.getvalue()

    def make_due(self, schedule):
        InventoryRefreshSchedule.objects.filter(pk=schedule.pk).update(next_run_at=timezone.now())

    def test_schedule_defaults_permissions_and_settings_audit(self):
        self.assertEqual(self.client.get(self.url).status_code, 401)
        role = Role.objects.create(code="schedule_operator", name="库存设置")
        role.permissions.add(Permission.objects.create(code="inventory_settings.view", name="查看库存设置"))
        user_model = get_user_model()
        user = user_model.objects.create(username="scheduler", role=role, status=user_model.Status.ACTIVE)
        self.client.force_authenticate(user)
        default = self.client.get(self.url).json()["data"]
        self.assertFalse(default["is_enabled"])
        self.assertEqual(default["interval_minutes"], 60)
        self.assertFalse(InventoryRefreshSchedule.objects.exists())
        self.assertEqual(self.client.patch(self.url, {"is_enabled": True}).status_code, 403)
        role.permissions.add(Permission.objects.create(code="inventory.manage_connections", name="管理海外仓连接"))
        self.assertEqual(self.client.patch(self.url, {"interval_minutes": 0}).status_code, 400)
        response = self.client.patch(self.url, {"is_enabled": True, "interval_minutes": 15})
        self.assertEqual(response.status_code, 200, response.json())
        self.assertIsNotNone(response.json()["data"]["next_run_at"])
        self.assertEqual(OperationLog.objects.filter(action="inventory_stock.schedule_update").count(), 1)
        self.client.patch(self.url, {"is_enabled": True, "interval_minutes": 15})
        self.assertEqual(OperationLog.objects.filter(action="inventory_stock.schedule_update").count(), 1)
        self.assertIn(f"到期来源：{self.source.pk}", self.execute("--dry-run"))
        self.adapter.read_warehouse_stock.assert_not_called()
        disabled = self.client.patch(self.url, {"is_enabled": False}).json()["data"]
        self.assertIsNone(disabled["next_run_at"])
        self.assertIn("到期来源：无", self.execute("--dry-run"))

    def test_transient_failure_retries_then_recovers_to_regular_interval(self):
        schedule = InventoryRefreshSchedule.objects.create(source=self.source, is_enabled=True, next_run_at=timezone.now())
        self.adapter.read_warehouse_stock.side_effect = ERPConnectionError("erp_timeout", "超时", status_code=504)
        for attempt, delay in enumerate((2, 5, 15, 60), start=1):
            self.make_due(schedule)
            with self.assertRaisesMessage(CommandError, "失败 1"):
                self.execute()
            schedule.refresh_from_db()
            self.assertEqual(schedule.retry_count, attempt if attempt < 4 else 0)
            self.assertEqual(schedule.last_failure_code, "erp_timeout")
            self.assertEqual(schedule.next_run_at - schedule.last_finished_at, timedelta(minutes=delay))
            self.assertIn("到期来源：无", self.execute("--dry-run"))
            InventoryStockSource.objects.filter(pk=self.source.pk).update(refresh_blocked_until=None)
        self.adapter.read_warehouse_stock.side_effect = None
        self.make_due(schedule)
        self.assertIn("成功 1", self.execute())
        schedule.refresh_from_db()
        self.assertEqual(schedule.last_status, InventoryRefreshSchedule.Status.SUCCESS)
        self.assertEqual(schedule.last_failure_code, "")
        self.assertEqual(InventoryStockSnapshot.objects.count(), 1)

    def test_busy_source_defers_and_skips_an_already_claimed_schedule(self):
        schedule = InventoryRefreshSchedule.objects.create(source=self.source, is_enabled=True, next_run_at=timezone.now())
        InventoryStockSource.objects.filter(pk=self.source.pk).update(
            refresh_token=uuid4(), refresh_blocked_until=timezone.now() + timedelta(minutes=2),
        )
        self.assertIn("延后 1", self.execute())
        schedule.refresh_from_db()
        self.assertEqual(schedule.retry_count, 0)
        self.assertEqual(schedule.next_run_at - schedule.last_finished_at, timedelta(minutes=1))
        self.adapter.read_warehouse_stock.assert_not_called()

        InventoryStockSource.objects.filter(pk=self.source.pk).update(refresh_token=None, refresh_blocked_until=None)
        self.make_due(schedule)

        def read(**kwargs):
            self.assertIsNone(run_refresh_schedule(schedule.pk))
            return ()

        self.adapter.read_warehouse_stock.side_effect = read
        self.assertIn("成功 1", self.execute())
        self.adapter.read_warehouse_stock.assert_called_once()

    def test_permanent_error_keeps_normal_interval_and_disabled_source_is_not_selected(self):
        schedule = InventoryRefreshSchedule.objects.create(source=self.source, is_enabled=True, next_run_at=timezone.now())
        self.adapter.read_warehouse_stock.side_effect = ERPConnectionError("erp_stock_access_denied", "无权限")
        with self.assertRaisesMessage(CommandError, "失败 1"):
            self.execute()
        schedule.refresh_from_db()
        self.assertEqual(schedule.retry_count, 0)
        self.assertEqual(schedule.next_run_at - schedule.last_finished_at, timedelta(minutes=60))
        self.source.connection.is_active = False
        self.source.connection.save(update_fields=["is_active"])
        self.make_due(schedule)
        self.assertIn("到期来源：无", self.execute("--dry-run"))
