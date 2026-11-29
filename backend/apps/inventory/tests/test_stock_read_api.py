"""
-*- coding: utf-8 -*-
@File  : test_stock_read_api.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 检查库存查询权限、数据范围和空库存状态
"""

from datetime import timedelta
from decimal import Decimal
from io import BytesIO
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.test import override_settings
from django.utils import timezone
from openpyxl import load_workbook
from rest_framework.test import APIClient, APITestCase

from apps.audit.models import OperationLog
from apps.overseas_warehouse.providers.contracts.errors import ERPConnectionError
from apps.overseas_warehouse.providers.contracts.product import ProductDetail, ProductSpecifications
from apps.overseas_warehouse.providers.contracts.stock import StockPage, StockRecord
from apps.inventory.models import InventoryStockRecord, InventoryStockSnapshot
from apps.overseas_warehouse.models import (
    InventoryConnection,
    InventoryProvider,
    InventorySite,
    InventoryStockSource,
)
from apps.inventory.services.stock_scope import stock_scope_fingerprint
from apps.rbac.models import Permission, Role


class StockReadApiTests(APITestCase):
    url = "/api/inventory/stock-sources/"
    settings_url = "/api/inventory/stock-source-settings/"
    live_stock_url = "/api/inventory/stock/"
    live_product_url = "/api/inventory/products/detail/"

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

    def grant_settings_permission(self, code):
        self.role.permissions.add(Permission.objects.create(code=code, name=code))

    @patch("apps.inventory.services.live_stock.get_adapter")
    def test_live_stock_and_product_detail_use_erp_without_mapping(self, get_adapter):
        adapter = get_adapter.return_value
        adapter.account_fingerprint = "test-account"
        item = StockRecord(
            "WH-1", "TH", "SKU-A", None, Decimal("0"), None, None, None, "商品 A",
            image_url="https://images.example.test/sku-a.jpg",
        )
        adapter.get_stock.return_value = StockPage(items=(item,), count=1)
        adapter.get_product_detail.return_value = ProductDetail(
            "SKU-A", name="商品 A", images=("https://images.example.test/sku-a.jpg",),
            specifications=ProductSpecifications(weight="1.2"),
        )
        response = self.client.get(
            self.live_stock_url, {"source_id": self.source.pk, "external_sku": "SKU-A", "page_size": 10},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Cache-Control"], "private, no-store")
        data = response.json()["data"]
        self.assertEqual(data["data_source"], "live")
        self.assertIsNone(data["snapshot_id"])
        self.assertEqual(data["results"][0]["product_name"], "商品 A")
        self.assertEqual(data["results"][0]["image_url"], "https://images.example.test/sku-a.jpg")
        self.assertEqual(data["results"][0]["available"], "0")
        adapter.get_stock.assert_called_once_with(
            warehouse_code="WH-1", external_sku="SKU-A", page=1, page_size=10, include_images=True,
        )

        response = self.client.get(self.live_product_url, {"source_id": self.source.pk, "external_sku": "SKU-A"})
        self.assertEqual(response.status_code, 200)
        data = response.json()["data"]
        self.assertEqual(data["stock"]["warehouse_code"], "WH-1")
        self.assertEqual(data["product"]["external_sku"], "SKU-A")
        self.assertEqual(data["product"]["images"], ["https://images.example.test/sku-a.jpg"])
        self.assertEqual(data["product"]["specifications"]["weight"], "1.2")
        self.assertIsNone(data["product"]["specifications"]["width"])
        adapter.get_product_detail.assert_called_once_with(external_sku="SKU-A")
        self.assertFalse(InventoryStockSnapshot.objects.exists())

    @patch("apps.inventory.services.live_stock.get_adapter")
    def test_live_queries_return_error_even_with_a_saved_snapshot(self, get_adapter):
        adapter = get_adapter.return_value
        adapter.account_fingerprint = "test-account"
        matching = self.snapshot()
        self.row(matching, sku="SKU-A", available=Decimal("2"))
        adapter.get_product_detail.return_value = ProductDetail("SKU-A", name="商品 A")
        adapter.get_stock.side_effect = ERPConnectionError("erp_timeout", "请求超时", status_code=504)
        for url in (self.live_stock_url, self.live_product_url):
            with self.subTest(url=url):
                response = self.client.get(url, {"source_id": self.source.pk, "external_sku": "SKU-A"})
                self.assertEqual(response.status_code, 504)
                self.assertEqual(response.json()["message"], "请求超时")
                self.assertIsNone(response.json()["data"])
        matching.refresh_from_db()
        self.assertIsNone(matching.last_fallback_at)

        adapter.get_stock.side_effect = ERPConnectionError("erp_stock_access_denied", "无权限")
        denied = self.client.get(self.live_stock_url, {"source_id": self.source.pk})
        self.assertEqual(denied.status_code, 502)
        self.assertIsNone(denied.json()["data"])

    @patch("apps.inventory.services.live_stock.get_adapter")
    def test_live_queries_require_visible_source_in_query_params(self, get_adapter):
        self.source.is_active = False
        self.source.save(update_fields=["is_active"])
        for url in (self.live_stock_url, self.live_product_url):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url, {"external_sku": "SKU-A"}).status_code, 400)
                self.assertEqual(self.client.get(url, {"source_id": 0, "external_sku": "SKU-A"}).status_code, 400)
                self.assertEqual(
                    self.client.get(url, {"source_id": self.source.pk, "external_sku": "SKU-A"}).status_code, 404,
                )
        get_adapter.assert_not_called()

    def test_stock_navigation_only_lists_enabled_and_bound_choices(self):
        site = InventorySite.objects.create(
            provider=self.provider, code="th", name="泰国站", country_code="TH",
        )
        inactive_site = InventorySite.objects.create(
            provider=self.provider, code="my", name="马来站", country_code="MY", is_active=False,
        )
        warehouse = InventoryStockSource.objects.create(
            connection=self.connection, site=site, warehouse_code="055",
        )
        InventoryStockSource.objects.create(
            connection=self.connection, site=inactive_site, warehouse_code="058",
        )
        InventoryStockSource.objects.create(
            connection=self.connection, site=site, warehouse_code="057", is_active=False,
        )
        InventoryProvider.objects.create(code="no_sources", name="暂未接入")
        url = f"{self.url}navigation/"

        providers = self.client.get(url).json()["data"]
        self.assertEqual(providers["level"], "provider")
        self.assertEqual(providers["options"], [{"id": self.provider.pk, "code": "yuancang", "name": "元仓"}])
        sites = self.client.get(url, {"provider_id": self.provider.pk}).json()["data"]
        self.assertEqual(sites["level"], "site")
        self.assertEqual(sites["unbound_warehouse_count"], 1)
        self.assertEqual(sites["options"], [{"id": site.pk, "code": "th", "name": "泰国站", "country_code": "TH"}])
        warehouses = self.client.get(url, {"provider_id": self.provider.pk, "site_id": site.pk}).json()["data"]
        self.assertEqual(warehouses["level"], "warehouse")
        self.assertEqual(warehouses["options"], [{"id": warehouse.pk, "warehouse_code": "055", "name": "055"}])
        self.assertEqual(self.client.get(url, {"site_id": site.pk}).status_code, 400)
        self.assertEqual(self.client.get(url, {
            "provider_id": self.provider.pk, "site_id": inactive_site.pk,
        }).status_code, 404)
        self.get_adapter.assert_not_called()

    def test_stock_navigation_identifies_same_code_across_connections_and_enforces_permissions(self):
        site = InventorySite.objects.create(
            provider=self.provider, code="th", name="泰国站", country_code="TH",
        )
        self.source.site = site
        self.source.save(update_fields=["site"])
        connection = InventoryConnection.objects.create(
            provider=self.provider, code="other", name="另一连接", adapter="yuancang", credential_profile="other",
        )
        duplicate = InventoryStockSource.objects.create(
            connection=connection, site=site, warehouse_code=self.source.warehouse_code,
        )
        url = f"{self.url}navigation/"
        params = {"provider_id": self.provider.pk, "site_id": site.pk}
        options = self.client.get(url, params).json()["data"]["options"]
        self.assertEqual({row["id"] for row in options}, {self.source.pk, duplicate.pk})
        self.assertEqual(len({row["name"] for row in options}), 2)
        self.assertNotIn("credential_profile", options[0])
        self.role.permissions.remove(self.permission)
        self.grant_settings_permission("inventory_settings.view")
        self.assertEqual(self.client.get(url, params).status_code, 403)

    @override_settings(CORS_ALLOWED_ORIGINS=["http://127.0.0.1:5173"])
    def test_detail_export_uses_pinned_snapshot_and_same_filters_as_list(self):
        self.grant_settings_permission("inventory.export_excel")
        previous = self.snapshot(fetched_at=timezone.now() - timedelta(hours=1))
        previous.last_fallback_at = timezone.now()
        previous.last_fallback_code = "erp_timeout"
        previous.save(update_fields=["last_fallback_at", "last_fallback_code"])
        selected = self.row(previous, sku="=SKU-1", available=Decimal("0.00000001"))
        self.row(previous, position=1, sku="SKU-2", available=Decimal("0"))
        self.row(self.snapshot(), sku="SKU-NEW", available=Decimal("1"))
        filters = {"snapshot_id": previous.pk, "availability": "low", "low_stock_threshold": "1"}
        listing = self.client.get(self.stock_url, filters).json()["data"]
        response = self.client.post(
            f"{self.stock_url}export/", filters, format="json", HTTP_ORIGIN="http://127.0.0.1:5173",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["X-Export-Version"], "inventory-stock-detail-export-v1")
        self.assertIn(f"inventory-stock-{self.source.pk}-{previous.pk}.xlsx", response["Content-Disposition"])
        self.assertEqual(response["Access-Control-Allow-Origin"], "http://127.0.0.1:5173")
        exposed_headers = {header.strip().lower() for header in response["Access-Control-Expose-Headers"].split(",")}
        self.assertIn("content-disposition", exposed_headers)
        self.assertIn("x-export-version", exposed_headers)
        workbook = load_workbook(BytesIO(response.content))
        try:
            sheet = workbook["单仓库存明细"]
            self.assertEqual(sheet.max_row, 2)
            self.assertEqual(sheet["A2"].value, str(selected.pk))
            self.assertEqual(sheet["C2"].value, "=SKU-1")
            self.assertEqual(sheet["C2"].data_type, "s")
            self.assertIsNone(sheet["E2"].value)
            self.assertEqual(sheet["F2"].value, listing["results"][0]["available"])
            self.assertEqual(sheet["J2"].value, "low_stock")
            self.assertEqual(workbook["快照信息"]["B4"].value, str(previous.pk))
            self.assertEqual(workbook["快照信息"]["B7"].value, "erp_timeout")
        finally:
            workbook.close()
        log = OperationLog.objects.get(action="inventory_stock.export_excel")
        self.assertEqual(log.changes, {"snapshot_id": previous.pk, "exported_record_count": 1})
        self.adapter.read_warehouse_stock.assert_not_called()

    def test_detail_export_requires_both_permissions_and_a_current_scope_snapshot(self):
        valid = self.snapshot()
        self.row(valid)
        outside_scope = self.snapshot(account="other-account")
        url = f"{self.stock_url}export/"
        self.assertEqual(self.client.post(url, {"snapshot_id": valid.pk}).status_code, 403)
        self.grant_settings_permission("inventory.export_excel")
        self.role.permissions.remove(self.permission)
        self.assertEqual(self.client.post(url, {"snapshot_id": valid.pk}).status_code, 403)
        self.role.permissions.add(self.permission)
        self.assertEqual(self.client.post(url, {}).status_code, 400)
        self.assertEqual(self.client.post(url, {"snapshot_id": valid.pk, "page": 2}).status_code, 400)
        self.assertEqual(self.client.post(url, {"snapshot_id": outside_scope.pk}).status_code, 404)
        with patch("apps.inventory.services.stock_detail_export.MAX_EXPORT_RECORDS", 0):
            response = self.client.post(url, {"snapshot_id": valid.pk})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["errors"]["code"], "inventory_stock_export_too_large")
        self.assertFalse(OperationLog.objects.filter(action="inventory_stock.export_excel").exists())

    def test_detail_export_selects_rows_and_columns_in_request_order(self):
        self.grant_settings_permission("inventory.export_excel")
        saved = self.snapshot()
        first = self.row(saved, sku="SKU-1")
        second = self.row(saved, position=1, sku="SKU-2", available=Decimal("0"))
        url = f"{self.stock_url}export/"
        response = self.client.post(url, {
            "snapshot_id": saved.pk, "record_ids": [second.pk, first.pk],
            "fields": ["external_sku", "available"],
        }, format="json")
        self.assertEqual(response.status_code, 200)
        workbook = load_workbook(BytesIO(response.content))
        try:
            self.assertEqual(list(workbook["单仓库存明细"].values), [
                ("ERP SKU", "可用库存"), ("SKU-2", "0.00000000"), ("SKU-1", None),
            ])
        finally:
            workbook.close()
        audit = OperationLog.objects.get(action="inventory_stock.export_excel")
        self.assertEqual(audit.changes["exported_fields"], ["external_sku", "available"])
        self.assertTrue(audit.changes["selected_only"])
        self.assertEqual(audit.changes["exported_record_count"], 2)

        response = self.client.post(url, {"snapshot_id": saved.pk, "fields": ["total"]}, format="json")
        self.assertEqual(response.status_code, 200)
        workbook = load_workbook(BytesIO(response.content))
        try:
            self.assertEqual(list(workbook["单仓库存明细"].values), [("总库存",), (None,), (None,)])
        finally:
            workbook.close()

    def test_detail_export_rejects_partial_selection_and_invalid_lists(self):
        self.grant_settings_permission("inventory.export_excel")
        saved = self.snapshot()
        record = self.row(saved, sku="SKU-1")
        other = self.row(self.snapshot(), sku="SKU-2")
        url = f"{self.stock_url}export/"
        for options in (
            {"record_ids": [record.pk, other.pk]},
            {"record_ids": [record.pk], "keyword": "not-found"},
        ):
            with self.subTest(options=options):
                response = self.client.post(url, {"snapshot_id": saved.pk, **options}, format="json")
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()["errors"]["code"], "inventory_stock_export_selection_unavailable")
        for options in ({"record_ids": [record.pk, record.pk]}, {"fields": ["total", "total"]}, {"fields": []}):
            with self.subTest(options=options):
                self.assertEqual(
                    self.client.post(url, {"snapshot_id": saved.pk, **options}, format="json").status_code, 400,
                )
        self.assertFalse(OperationLog.objects.filter(action="inventory_stock.export_excel").exists())

    def test_low_stock_threshold_and_snapshot_fallback_are_visible_in_query(self):
        snapshot = self.snapshot()
        snapshot.last_fallback_at = timezone.now()
        snapshot.last_fallback_code = "erp_timeout"
        snapshot.save(update_fields=["last_fallback_at", "last_fallback_code"])
        for position, amount in enumerate((None, "-1", "0", "3", "5")):
            self.row(snapshot, position=position, available=Decimal(amount) if amount is not None else None)

        response = self.client.get(self.stock_url, {"low_stock_threshold": "5"})
        self.assertEqual(response.status_code, 200)
        data = response.json()["data"]
        self.assertEqual([row["availability_status"] for row in data["results"]], [
            "unknown", "negative", "out_of_stock", "low_stock", "available",
        ])
        self.assertEqual(data["snapshot"]["last_fallback_code"], "erp_timeout")
        self.assertIsNotNone(data["snapshot"]["last_fallback_at"])
        low = self.client.get(self.stock_url, {"availability": "low", "low_stock_threshold": "5"})
        self.assertEqual([row["position"] for row in low.json()["data"]["results"]], [3])
        self.assertEqual(self.client.get(self.stock_url, {"availability": "low"}).status_code, 400)

    def test_settings_create_and_filter_sources_with_inactive_connections(self):
        self.grant_settings_permission("inventory_settings.view")
        self.grant_settings_permission("inventory.manage_connections")
        connection = InventoryConnection.objects.create(
            provider=self.provider, code="secondary", name="备用账号", adapter="yuancang",
            credential_profile="default", is_active=False,
        )
        payload = {"connection_id": connection.pk, "warehouse_code": " WH-1 "}
        response = self.client.post(self.settings_url, payload, format="json")
        self.assertEqual(response.status_code, 201, response.json())
        source = response.json()["data"]
        self.assertEqual(source["warehouse_code"], "WH-1")
        self.assertIsNone(source["site_id"])
        self.assertEqual(source["external_site_code"], "")
        listed = self.client.get(self.settings_url, {
            "connection_id": connection.pk, "provider_id": self.provider.pk, "keyword": "wh-1",
        }).json()["data"]
        self.assertEqual(listed["results"], [source])
        self.assertEqual(self.client.get(f"{self.settings_url}{source['id']}/").json()["data"], source)
        self.assertEqual(self.client.get(self.url).json()["data"]["count"], 1)
        duplicate = self.client.post(self.settings_url, payload, format="json")
        self.assertEqual(duplicate.status_code, 409)
        self.assertEqual(duplicate.json()["errors"]["code"], "inventory_stock_source_conflict")
        log = OperationLog.objects.get(action="inventory_stock_sources.create")
        self.assertEqual(log.target_id, str(source["id"]))
        self.assertEqual(log.changes["connection_id"], connection.pk)
        self.assertIn("登记了仓库来源", log.summary)
        self.get_adapter.assert_not_called()

    def test_settings_binding_hides_previous_scope_without_deleting_snapshots(self):
        self.grant_settings_permission("inventory.manage_connections")
        site = InventorySite.objects.create(
            provider=self.provider, code="th", name="泰国站", country_code="TH",
        )
        old = self.snapshot()
        self.row(old)
        url = f"{self.settings_url}{self.source.pk}/"
        response = self.client.patch(url, {"site_id": site.pk}, format="json")
        self.assertEqual(response.status_code, 200, response.json())
        self.assertEqual(response.json()["data"]["site_id"], site.pk)
        self.assertEqual(response.json()["data"]["external_site_code"], "TH")
        self.assertEqual(self.client.get(self.stock_url).json()["data"]["stock_status"], "not_synced")
        self.assertEqual(self.client.get(self.stock_url, {"snapshot_id": old.pk}).status_code, 404)
        self.assertTrue(old.records.exists())
        log = OperationLog.objects.get(action="inventory_stock_sources.update")
        self.assertEqual(log.changes, {"site_id": {"before": None, "after": site.pk}})
        self.assertEqual(self.client.patch(url, {"site_id": site.pk}, format="json").status_code, 400)
        self.assertEqual(
            self.client.patch(url, {"site_id": None, "external_site_code": ""}, format="json").status_code,
            200,
        )

    def test_settings_validate_site_and_permissions_without_changing_source(self):
        url = f"{self.settings_url}{self.source.pk}/"
        self.assertEqual(APIClient().get(self.settings_url).status_code, 401)
        self.assertEqual(self.client.get(self.settings_url).status_code, 403)
        self.grant_settings_permission("inventory_settings.view")
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.patch(url, {"site_id": None}, format="json").status_code, 403)
        log = OperationLog.objects.get(action="inventory.manage_connections")
        self.assertEqual(log.target_type, "inventory_stock_source")
        self.assertEqual(log.target_id, str(self.source.pk))
        self.grant_settings_permission("inventory.manage_connections")
        other = InventoryProvider.objects.create(code="other", name="其他")
        foreign_site = InventorySite.objects.create(
            provider=other, code="th", name="其他泰国站", country_code="TH",
        )
        response = self.client.patch(url, {"site_id": foreign_site.pk}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["errors"]["code"], "inventory_stock_source_invalid_site")
        self.assertEqual(self.client.patch(url, {"warehouse_code": "WH-2"}, format="json").status_code, 400)
        self.assertEqual(self.client.patch(url, {"connection_id": self.connection.pk}, format="json").status_code, 400)
        self.assertEqual(self.client.post(self.settings_url, {
            "connection_id": 999999, "warehouse_code": "WH-2",
        }, format="json").status_code, 400)
        self.assertFalse(OperationLog.objects.filter(action="inventory_stock_sources.update").exists())

    def test_settings_roll_back_writes_when_audit_fails(self):
        self.grant_settings_permission("inventory.manage_connections")
        with patch("apps.overseas_warehouse.services.stock_source.create_operation_log", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.client.post(self.settings_url, {
                    "connection_id": self.connection.pk, "warehouse_code": "WH-2",
                }, format="json")
            with self.assertRaises(RuntimeError):
                self.client.patch(f"{self.settings_url}{self.source.pk}/", {
                    "external_site_code": "MY",
                }, format="json")
        self.assertFalse(InventoryStockSource.objects.filter(warehouse_code="WH-2").exists())
        self.source.refresh_from_db()
        self.assertEqual(self.source.external_site_code, "TH")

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
