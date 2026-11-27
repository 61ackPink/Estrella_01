"""
-*- coding: utf-8 -*-
@File  : test_stock_read_api.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 检查库存查询权限、数据范围和空库存状态
"""

from datetime import timedelta
from decimal import Decimal
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from apps.inventory.erp.errors import ERPConnectionError
from apps.inventory.models import (
    InventoryConnection,
    InventoryProvider,
    InventorySite,
    InventoryStockRecord,
    InventoryStockSnapshot,
    InventoryStockSource,
)
from apps.inventory.services.stock_scope import stock_scope_fingerprint
from apps.rbac.models import Permission, Role


class StockReadApiTests(APITestCase):
    url = "/api/inventory/stock-sources/"

    def setUp(self):
        user_model = get_user_model()
        self.role = Role.objects.create(code="inventory_reader", name="库存查看")
        self.user = user_model.objects.create(
            username="inventory_reader", status=user_model.Status.ACTIVE, role=self.role,
        )
        self.permission = Permission.objects.create(code="inventory.view", name="查看库存")
        self.role.permissions.add(self.permission)
        self.client.force_authenticate(self.user)

        self.provider = InventoryProvider.objects.create(code="yuancang", name="元仓")
        self.connection = InventoryConnection.objects.create(
            provider=self.provider, code="main", name="主账号", adapter="yuancang",
            credential_profile="default",
        )
        self.source = InventoryStockSource.objects.create(
            connection=self.connection, warehouse_code="WH-1", external_site_code="TH",
        )
        self.stock_url = f"{self.url}{self.source.pk}/stock/"
        self.adapter = Mock(account_fingerprint="test-account")
        adapter_patch = patch("apps.inventory.services.stock_query.get_adapter", return_value=self.adapter)
        self.get_adapter = adapter_patch.start()
        self.addCleanup(adapter_patch.stop)

    def snapshot(self, *, source=None, account=None, fetched_at=None):
        source = source or self.source
        return InventoryStockSnapshot.objects.create(
            source=source,
            account_fingerprint=stock_scope_fingerprint(source, account or self.adapter.account_fingerprint),
            fetched_at=fetched_at or timezone.now(),
        )

    def row(self, snapshot, position=0, sku="SKU-1", available=None):
        return InventoryStockRecord.objects.create(
            snapshot=snapshot, position=position, external_sku=sku, available=available,
        )

    def test_list_sources_hides_disabled_or_misbound_sources_and_omits_connection(self):
        site = InventorySite.objects.create(
            provider=self.provider, code="th", name="泰国站", country_code="TH",
        )
        self.source.site = site
        self.source.save()
        other = InventoryProvider.objects.create(code="other", name="其他")
        other_site = InventorySite.objects.create(
            provider=other, code="th", name="其他泰国站", country_code="TH",
        )
        InventoryStockSource.objects.create(
            connection=self.connection, warehouse_code="WH-2", site=other_site,
        )
        data = self.client.get(self.url, {"provider_id": self.provider.pk, "site_id": site.pk}).json()["data"]
        self.assertEqual(data["results"], [{
            "id": self.source.pk, "provider_id": self.provider.pk, "site_id": site.pk,
            "warehouse_code": "WH-1", "external_site_code": "TH",
        }])
        self.assertEqual(self.client.get(self.url).json()["data"]["count"], 1)
        site.is_active = False
        site.save()
        self.assertEqual(self.client.get(self.url).json()["data"]["count"], 0)
        self.assertEqual(self.client.get(self.stock_url).status_code, 404)
        self.get_adapter.assert_not_called()

    def test_missing_snapshot_differs_from_present_empty_snapshot(self):
        InventoryStockSnapshot.objects.create(source=self.source, fetched_at=timezone.now())
        initial = self.client.get(self.stock_url).json()["data"]
        self.assertEqual(initial["stock_status"], "not_synced")
        self.assertIsNone(initial["snapshot"])
        self.assertEqual(initial["count"], 0)
        saved = self.snapshot()
        empty = self.client.get(self.stock_url).json()["data"]
        self.assertEqual(empty["stock_status"], "snapshot_available")
        self.assertEqual(empty["snapshot"]["id"], saved.pk)
        self.assertEqual(empty["results"], [])
        self.adapter.read_warehouse_stock.assert_not_called()

    def test_filters_and_pagination_can_pin_snapshot(self):
        old = self.snapshot(fetched_at=timezone.now() - timedelta(minutes=1))
        self.row(old, sku="old")
        current = self.snapshot()
        self.row(current, sku="sku-zero", available=Decimal("0"))
        unknown = self.row(current, position=1, sku="sku-unknown")
        self.row(current, position=2, sku="sku-positive", available=Decimal("2.25"))
        data = self.client.get(self.stock_url, {"page": 2, "page_size": 1}).json()["data"]
        self.assertEqual((data["count"], data["snapshot"]["id"]), (3, current.pk))
        self.assertEqual(data["results"][0]["id"], unknown.pk)
        self.assertIsNone(data["results"][0]["available"])
        zero = self.client.get(self.stock_url, {"keyword": "ZERO", "availability": "zero"}).json()["data"]
        self.assertEqual(zero["results"][0]["available"], "0.00000000")
        pinned = self.client.get(self.stock_url, {"snapshot_id": old.pk}).json()["data"]
        self.assertEqual(pinned["results"][0]["external_sku"], "old")
        self.assertEqual(self.client.get(self.stock_url, {"availability": "invalid"}).status_code, 400)

    def test_detail_checks_source_and_account_scope(self):
        good = self.row(self.snapshot())
        wrong_account = self.row(self.snapshot(account="other-account"))
        other_source = InventoryStockSource.objects.create(connection=self.connection, warehouse_code="WH-2")
        wrong_source = self.row(self.snapshot(source=other_source))
        data = self.client.get(f"{self.stock_url}{good.pk}/").json()["data"]
        self.assertEqual(data["record"]["id"], good.pk)
        self.assertEqual(data["snapshot"]["id"], good.snapshot_id)
        for record in (wrong_account, wrong_source):
            self.assertEqual(self.client.get(f"{self.stock_url}{record.pk}/").status_code, 404)
            self.assertEqual(
                self.client.get(self.stock_url, {"snapshot_id": record.snapshot_id}).status_code, 404,
            )

    def test_permission_and_missing_credentials_do_not_return_inventory(self):
        self.snapshot()
        self.assertEqual(APIClient().get(self.stock_url).status_code, 401)
        self.role.permissions.clear()
        self.assertEqual(self.client.get(self.stock_url).status_code, 403)
        self.get_adapter.assert_not_called()
        self.role.permissions.add(self.permission)
        self.get_adapter.side_effect = ERPConnectionError("erp_configuration_missing", "配置缺失。", status_code=503)
        response = self.client.get(self.stock_url)
        self.assertEqual(response.status_code, 503)
        self.assertIsNone(response.json()["data"])
        self.assertEqual(response.json()["errors"]["code"], "erp_configuration_missing")
