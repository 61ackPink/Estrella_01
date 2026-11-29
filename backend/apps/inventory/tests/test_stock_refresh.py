"""
-*- coding: utf-8 -*-
@File  : test_stock_refresh.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 检查完整仓库刷新、原子入库和旧数据回退
"""

from datetime import timedelta
from decimal import Decimal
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
from apps.overseas_warehouse.providers.contracts.stock import StockRecord
from apps.inventory.models import InventoryStockSnapshot
from apps.overseas_warehouse.models import (
    InventoryConnection,
    InventoryProvider,
    InventoryStockSource,
)
from apps.inventory.services.stock_refresh import refresh_warehouse_stock
from apps.rbac.models import Permission, Role


class StockRefreshTests(APITestCase):
    def setUp(self):
        provider = InventoryProvider.objects.create(code="yuancang", name="元仓")
        self.connection = InventoryConnection.objects.create(
            provider=provider, code="main", name="主账号", adapter="yuancang",
            credential_profile="default",
        )
        self.source = InventoryStockSource.objects.create(
            connection=self.connection, warehouse_code="WH-1", external_site_code="TH",
        )
        self.adapter = Mock(account_fingerprint="test-account")
        adapter_patch = patch("apps.inventory.services.stock_refresh.get_adapter", return_value=self.adapter)
        adapter_patch.start()
        self.addCleanup(adapter_patch.stop)

    def row(self, total):
        return StockRecord("WH-1", "TH", "SKU-1", total, None, None, None, None)

    def refresh(self):
        return refresh_warehouse_stock(self.source.pk)

    def authorize_refresh(self):
        role = Role.objects.create(code="stock_refresher", name="库存查看")
        role.permissions.add(Permission.objects.create(code="inventory.view", name="查看库存"))
        users = get_user_model()
        user = users.objects.create(username="stock_refresher", role=role, status=users.Status.ACTIVE)
        self.client.force_authenticate(user)

    @property
    def refresh_url(self):
        return f"/api/inventory/stock-sources/{self.source.pk}/refresh/"

    def test_manual_refresh_checks_permissions_and_scope_before_requesting_erp(self):
        self.assertEqual(self.client.post(self.refresh_url).status_code, 401)
        self.authorize_refresh()
        self.assertEqual(self.client.post(self.refresh_url, {"warehouse_code": "other"}).status_code, 400)
        self.connection.is_active = False
        self.connection.save(update_fields=["is_active"])
        self.assertEqual(self.client.post(self.refresh_url).status_code, 404)
        self.adapter.read_warehouse_stock.assert_not_called()

    def test_manual_refresh_creates_snapshot_logs_and_rejects_repeated_requests(self):
        self.authorize_refresh()

        def read(**kwargs):
            duplicate = self.client.post(self.refresh_url)
            self.assertEqual(duplicate.status_code, 409)
            self.assertEqual(duplicate.json()["errors"]["code"], "inventory_stock_refresh_in_progress")
            return [self.row(Decimal("2"))]

        self.adapter.read_warehouse_stock.side_effect = read
        response = self.client.post(self.refresh_url)
        self.assertEqual(response.status_code, 200, response.json())
        snapshot = InventoryStockSnapshot.objects.get()
        self.assertEqual(response.json()["data"]["snapshot"]["id"], snapshot.pk)
        self.assertFalse(response.json()["data"]["is_stale"])
        self.assertEqual(snapshot.records.count(), 1)
        self.assertEqual(self.client.post(self.refresh_url).status_code, 429)
        self.adapter.read_warehouse_stock.assert_called_once_with(warehouse_code="WH-1")
        log = OperationLog.objects.get(action="inventory_stock.refresh")
        self.assertEqual(log.result, OperationLog.Result.SUCCESS)
        self.assertEqual(log.changes, {"snapshot_id": snapshot.pk, "is_stale": False})

    def test_manual_refresh_reports_fallback_and_audits_actual_failure(self):
        self.authorize_refresh()
        self.adapter.read_warehouse_stock.return_value = [self.row(Decimal("2"))]
        snapshot = self.refresh().snapshot
        self.adapter.read_warehouse_stock.side_effect = ERPConnectionError("erp_timeout", "超时", status_code=504)
        response = self.client.post(self.refresh_url)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["data"]["is_stale"])
        self.assertEqual(response.json()["data"]["snapshot"]["id"], snapshot.pk)
        self.assertEqual(response.json()["data"]["failure_code"], "erp_timeout")
        snapshot.refresh_from_db()
        self.assertEqual(snapshot.last_fallback_code, "erp_timeout")
        self.assertGreaterEqual(snapshot.last_fallback_at, snapshot.fetched_at)
        log = OperationLog.objects.get(action="inventory_stock.refresh")
        self.assertEqual(log.result, OperationLog.Result.FAILED)
        self.assertEqual(log.failure_code, "erp_timeout")
        self.assertEqual(InventoryStockSnapshot.objects.count(), 1)

        InventoryStockSource.objects.filter(pk=self.source.pk).update(refresh_blocked_until=None)
        self.adapter.account_fingerprint = "other-account"
        response = self.client.post(self.refresh_url)
        self.assertEqual(response.status_code, 504)
        self.assertIsNone(response.json()["data"])
        self.assertEqual(OperationLog.objects.filter(action="inventory_stock.refresh").count(), 2)

    def test_manual_refresh_cannot_publish_or_clear_a_newer_attempt(self):
        self.authorize_refresh()
        replacement = uuid4()

        def replace_token(**kwargs):
            InventoryStockSource.objects.filter(pk=self.source.pk).update(
                refresh_token=replacement, refresh_blocked_until=timezone.now() + timedelta(minutes=1),
            )
            return [self.row(Decimal("2"))]

        self.adapter.read_warehouse_stock.side_effect = replace_token
        response = self.client.post(self.refresh_url)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["errors"]["code"], "inventory_stock_refresh_expired")
        self.assertFalse(InventoryStockSnapshot.objects.exists())
        self.source.refresh_from_db()
        self.assertEqual(self.source.refresh_token, replacement)

    def test_manual_refresh_rolls_back_snapshot_if_audit_write_fails(self):
        self.authorize_refresh()
        self.adapter.read_warehouse_stock.return_value = [self.row(Decimal("2"))]
        with patch("apps.inventory.services.guarded_stock_refresh.create_operation_log", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.client.post(self.refresh_url)
        self.assertFalse(InventoryStockSnapshot.objects.exists())
        self.source.refresh_from_db()
        self.assertIsNone(self.source.refresh_token)

    def run_automatic_refresh(self, *arguments):
        stdout, stderr = StringIO(), StringIO()
        call_command("refresh_inventory_stock", *arguments, stdout=stdout, stderr=stderr)
        return stdout.getvalue()

    def test_automatic_refresh_preview_only_checks_source_visibility(self):
        output = self.run_automatic_refresh("--source-id", str(self.source.pk), "--dry-run")
        self.assertIn("来源已启用", output)
        self.connection.is_active = False
        self.connection.save(update_fields=["is_active"])
        with self.assertRaisesMessage(CommandError, "部分来源不可刷新"):
            self.run_automatic_refresh("--source-id", str(self.source.pk), "--dry-run")
        self.adapter.read_warehouse_stock.assert_not_called()
        self.assertFalse(OperationLog.objects.exists())
        self.assertFalse(InventoryStockSnapshot.objects.exists())

    def test_automatic_refresh_saves_snapshot_and_shares_manual_cooldown(self):
        self.authorize_refresh()
        self.adapter.read_warehouse_stock.return_value = [self.row(Decimal("2"))]
        output = self.run_automatic_refresh("--source-id", str(self.source.pk), "--source-id", str(self.source.pk))
        self.assertIn("成功 1，回退 0，失败 0，跳过 0", output)
        self.assertEqual(InventoryStockSnapshot.objects.get().records.count(), 1)
        log = OperationLog.objects.get(action="inventory_stock.auto_refresh")
        self.assertIsNone(log.operator_id)
        self.assertTrue(log.summary.startswith("自动刷新了仓库"))
        self.assertEqual(self.client.post(self.refresh_url).status_code, 429)
        self.adapter.read_warehouse_stock.assert_called_once_with(warehouse_code="WH-1")

    def test_automatic_refresh_skips_in_progress_source_and_continues_after_fallback(self):
        second = InventoryStockSource.objects.create(connection=self.connection, warehouse_code="WH-2")
        third = InventoryStockSource.objects.create(
            connection=self.connection, warehouse_code="WH-3",
            refresh_token=uuid4(), refresh_blocked_until=timezone.now() + timedelta(minutes=1),
        )
        self.adapter.read_warehouse_stock.return_value = [self.row(Decimal("2"))]
        snapshot = self.refresh().snapshot
        self.adapter.read_warehouse_stock.reset_mock()

        def read(*, warehouse_code):
            if warehouse_code == "WH-1":
                raise ERPConnectionError("erp_timeout", "超时", status_code=504)
            return ()

        self.adapter.read_warehouse_stock.side_effect = read
        with self.assertRaisesMessage(CommandError, "成功 1，回退 1，失败 0，跳过 1"):
            self.run_automatic_refresh(
                "--source-id", str(self.source.pk), "--source-id", str(second.pk), "--source-id", str(third.pk),
            )
        snapshot.refresh_from_db()
        self.assertEqual(snapshot.last_fallback_code, "erp_timeout")
        self.assertEqual(InventoryStockSnapshot.objects.count(), 2)
        self.assertEqual(self.adapter.read_warehouse_stock.call_count, 2)
        self.assertEqual(OperationLog.objects.filter(action="inventory_stock.auto_refresh").count(), 2)

    def test_success_keeps_order_and_empty_result_can_replace_old_data(self):
        self.adapter.read_warehouse_stock.return_value = [
            self.row(Decimal("0")), self.row(Decimal("1.234567890")),
        ]
        first = self.refresh()
        self.assertFalse(first.is_stale)
        self.assertEqual(
            list(first.snapshot.records.values_list("total", flat=True)),
            [Decimal("0"), Decimal("1.23456789")],
        )
        self.adapter.read_warehouse_stock.return_value = ()
        self.assertEqual(self.refresh().snapshot.records.count(), 0)

    def test_transient_failure_falls_back_only_with_same_account_and_scope(self):
        self.adapter.read_warehouse_stock.return_value = [self.row(Decimal("2"))]
        saved = self.refresh().snapshot
        self.adapter.read_warehouse_stock.side_effect = ERPConnectionError("erp_timeout", "超时")
        result = self.refresh()
        self.assertEqual(result.snapshot, saved)
        self.assertTrue(result.is_stale)
        self.assertEqual(result.failure_code, "erp_timeout")

        self.adapter.account_fingerprint = "other-account"
        with self.assertRaises(ERPConnectionError):
            self.refresh()
        self.adapter.account_fingerprint = "test-account"
        self.source.warehouse_code = "WH-2"
        self.source.save()
        with self.assertRaises(ERPConnectionError):
            self.refresh()
        self.assertEqual(InventoryStockSnapshot.objects.count(), 1)

    def test_rejects_precision_loss_and_leaves_last_snapshot_intact(self):
        self.adapter.read_warehouse_stock.return_value = [self.row(Decimal("1"))]
        saved = self.refresh().snapshot
        self.adapter.read_warehouse_stock.return_value = [self.row(Decimal("0.000000001"))]
        result = self.refresh()
        self.assertEqual(result.snapshot, saved)
        self.assertEqual(result.failure_code, "erp_stock_unstorable")
        self.assertEqual(InventoryStockSnapshot.objects.count(), 1)

    def test_permission_failure_does_not_return_cached_stock(self):
        self.adapter.read_warehouse_stock.return_value = ()
        self.refresh()
        self.adapter.read_warehouse_stock.side_effect = ERPConnectionError(
            "erp_stock_access_denied", "无权查看",
        )
        with self.assertRaises(ERPConnectionError) as result:
            self.refresh()
        self.assertEqual(result.exception.code, "erp_stock_access_denied")

    def test_config_change_during_read_prevents_snapshot_publication(self):
        def switch_connection(**kwargs):
            InventoryConnection.objects.filter(pk=self.connection.pk).update(credential_profile="other")
            return ()

        self.adapter.read_warehouse_stock.side_effect = switch_connection
        with self.assertRaises(ERPConnectionError) as result:
            self.refresh()
        self.assertEqual(result.exception.code, "erp_stock_source_changed")
        self.assertFalse(InventoryStockSnapshot.objects.exists())

    def test_database_failure_rolls_back_created_snapshot(self):
        self.adapter.read_warehouse_stock.return_value = [self.row(Decimal("2"))]
        with patch("apps.inventory.services.stock_refresh.InventoryStockRecord.objects.bulk_create", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.refresh()
        self.assertFalse(InventoryStockSnapshot.objects.exists())
