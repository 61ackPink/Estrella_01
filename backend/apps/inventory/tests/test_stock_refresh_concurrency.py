"""
-*- coding: utf-8 -*-
@File  : test_stock_refresh_concurrency.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 用独立数据库连接验证同仓并发刷新
"""

from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from decimal import Decimal
from threading import Barrier, Event
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.db import connections
from django.test import TransactionTestCase, skipUnlessDBFeature
from rest_framework.test import APIClient

from apps.audit.models import OperationLog
from apps.overseas_warehouse.providers.contracts.stock import StockRecord
from apps.inventory.models import InventoryStockSnapshot
from apps.overseas_warehouse.models import (
    InventoryConnection,
    InventoryProvider,
    InventoryStockSource,
)
from apps.rbac.models import Permission, Role


class StockRefreshConcurrencyTests(TransactionTestCase):
    @skipUnlessDBFeature("has_select_for_update")
    def test_concurrent_requests_only_read_erp_once(self):
        provider = InventoryProvider.objects.create(code="yuancang", name="元仓")
        connection = InventoryConnection.objects.create(
            provider=provider, code="main", name="主账号", adapter="yuancang",
            credential_profile="default",
        )
        source = InventoryStockSource.objects.create(connection=connection, warehouse_code="WH-1")
        role = Role.objects.create(code="stock_refresher", name="库存查看")
        role.permissions.add(Permission.objects.create(code="inventory.view", name="查看库存"))
        users = get_user_model()
        user = users.objects.create(username="stock_refresher", role=role, status=users.Status.ACTIVE)
        url = f"/api/inventory/stock-sources/{source.pk}/refresh/"
        both_ready = Barrier(2, timeout=10)
        release_erp = Event()

        def call_refresh():
            try:
                client = APIClient()
                client.force_authenticate(users.objects.get(pk=user.pk))
                both_ready.wait()
                response = client.post(url)
                return response.status_code, response.json()
            finally:
                connections.close_all()

        def read_warehouse_stock(*, warehouse_code):
            # 让 ERP 等到另一个请求返回，才能验证数据库锁不会在等待 ERP 时一直占用。
            if not release_erp.wait(timeout=20):
                raise AssertionError("等待并发请求返回超时。")
            return [StockRecord(warehouse_code, None, "SKU-1", Decimal("2"), None, None, None, None)]

        adapter = Mock(account_fingerprint="test-account")
        adapter.read_warehouse_stock.side_effect = read_warehouse_stock
        with (
            patch("apps.inventory.services.stock_refresh.get_adapter", return_value=adapter),
            ThreadPoolExecutor(max_workers=2) as executor,
        ):
            futures = [executor.submit(call_refresh) for _ in range(2)]
            try:
                done, pending = wait(futures, timeout=10, return_when=FIRST_COMPLETED)
                self.assertEqual(len(done), 1, "另一个请求应在 ERP 返回前收到重复刷新响应。")
                status, payload = done.pop().result()
                self.assertEqual(status, 409, payload)
                self.assertEqual(payload["errors"]["code"], "inventory_stock_refresh_in_progress")
            finally:
                release_erp.set()
            status, payload = pending.pop().result(timeout=10)
            self.assertEqual(status, 200, payload)

            client = APIClient()
            client.force_authenticate(user)
            retry = client.post(url)
            self.assertEqual(retry.status_code, 429)
            self.assertEqual(retry.json()["errors"]["code"], "inventory_stock_refresh_cooldown")

        adapter.read_warehouse_stock.assert_called_once_with(warehouse_code=source.warehouse_code)
        snapshot = InventoryStockSnapshot.objects.get(source=source)
        self.assertEqual(snapshot.records.count(), 1)
        log = OperationLog.objects.get(action="inventory_stock.refresh")
        self.assertEqual(log.changes["snapshot_id"], snapshot.pk)
