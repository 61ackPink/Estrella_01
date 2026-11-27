"""
-*- coding: utf-8 -*-
@File  : test_stock_refresh.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 检查完整仓库刷新、原子入库和旧数据回退
"""

from decimal import Decimal
from unittest.mock import Mock, patch

from django.test import TestCase

from apps.inventory.erp.errors import ERPConnectionError
from apps.inventory.erp.stock import StockRecord
from apps.inventory.models import (
    InventoryConnection,
    InventoryProvider,
    InventoryStockSnapshot,
    InventoryStockSource,
)
from apps.inventory.services.stock_refresh import refresh_warehouse_stock


class StockRefreshTests(TestCase):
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
