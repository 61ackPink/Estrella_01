"""
-*- coding: utf-8 -*-
@File  : test_stock_read_api.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 检查库存查询权限、数据范围和空库存状态
"""

from decimal import Decimal
from io import BytesIO
from threading import Barrier
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import get_commands
from django.urls import Resolver404, resolve
from openpyxl import load_workbook
from rest_framework.test import APIClient, APITestCase

from apps.audit.models import OperationLog
from apps.overseas_warehouse.providers.contracts.errors import ERPConnectionError
from apps.overseas_warehouse.providers.contracts.product import ProductDetail, ProductSpecifications
from apps.overseas_warehouse.providers.contracts.stock import StockPage, StockRecord
from apps.audit.models import OperationLog
from apps.overseas_warehouse.models import (
    InventoryConnection,
    InventoryProvider,
    InventorySite,
    InventoryStockSource,
)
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

    def test_retired_inventory_routes_and_refresh_commands_are_unavailable(self):
        for path in (
            "stock-sources/", "stock-sources/1/stock/", "stock-sources/1/stock/2/",
            "stock-sources/1/refresh/", "stock-sources/1/stock/export/",
            "stock-source-settings/1/refresh-schedule/", "product-mappings/", "product-mappings/1/",
            "stock-summary/", "stock-summary/datasets/",
            "stock-summary/datasets/00000000-0000-0000-0000-000000000001/",
            "stock-summary/datasets/00000000-0000-0000-0000-000000000001/export/",
        ):
            with self.subTest(path=path), self.assertRaises(Resolver404):
                resolve(f"/api/inventory/{path}")
        self.assertNotIn("refresh_inventory_stock", get_commands())
        self.assertNotIn("run_inventory_refresh_schedules", get_commands())

    def grant_settings_permission(self, code):
        self.role.permissions.add(Permission.objects.create(code=code, name=code))

    @patch("apps.inventory.services.live_stock.get_adapter")
    def test_export_requires_both_permissions_before_calling_erp(self, get_adapter):
        url = "/api/inventory/stock/export/"
        payload = {"source_id": self.source.pk}
        self.assertEqual(self.client.post(url, payload).status_code, 403)
        self.assertTrue(OperationLog.objects.filter(
            failure_code="rbac_permission_denied", target_type="inventory_stock_source",
        ).exists())
        self.grant_settings_permission("inventory.export_stock")
        self.role.permissions.remove(self.permission)
        self.assertEqual(self.client.post(url, payload).status_code, 403)
        get_adapter.assert_not_called()

    @patch("apps.inventory.services.live_stock.get_adapter")
    def test_export_downloads_live_page_and_logs_success(self, get_adapter):
        self.grant_settings_permission("inventory.export_stock")
        adapter = get_adapter.return_value
        adapter.account_fingerprint = "test-account"
        item = StockRecord(
            "WH-1", "TH", "00123", None, Decimal("0"), Decimal("1.234567890123456789"),
            None, None, "=1+1",
        )
        adapter.get_stock.return_value = StockPage(items=(item,), count=11)
        response = self.client.post("/api/inventory/stock/export/", {
            "source_id": self.source.pk, "external_sku": "00123", "page": 2, "page_size": 10,
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Disposition"], 'attachment; filename="inventory-stock.xlsx"')
        self.assertEqual(response["Cache-Control"], "private, no-store")
        adapter.get_stock.assert_called_once_with(
            warehouse_code="WH-1", external_sku="00123", page=2, page_size=10, include_images=False,
        )
        workbook = load_workbook(BytesIO(response.content))
        sheet = workbook.active
        self.assertEqual(tuple(sheet.cell(2, col).value for col in range(1, 8)), (
            "WH-1", "TH", "00123", "=1+1", None, "0", "1.234567890123456789",
        ))
        self.assertEqual(sheet["D2"].data_type, "s")
        workbook.close()
        log = OperationLog.objects.get(action="inventory_stock.export_excel")
        self.assertEqual(log.target_id, str(self.source.pk))
        self.assertEqual(log.result, OperationLog.Result.SUCCESS)
        self.assertEqual(log.changes, {})

    @patch("apps.inventory.services.live_stock.get_adapter")
    def test_export_returns_erp_error_without_a_workbook(self, get_adapter):
        self.grant_settings_permission("inventory.export_stock")
        get_adapter.return_value.account_fingerprint = "test-account"
        get_adapter.return_value.get_stock.side_effect = ERPConnectionError(
            "erp_timeout", "请求超时，请重试。", status_code=504,
        )
        response = self.client.post("/api/inventory/stock/export/", {"source_id": self.source.pk})
        self.assertEqual(response.status_code, 504)
        self.assertEqual(response.json()["errors"]["code"], "erp_timeout")
        self.assertNotIn("Content-Disposition", response)
        log = OperationLog.objects.get(action="inventory_stock.export_excel")
        self.assertEqual(log.failure_code, "erp_timeout")
        self.assertEqual(log.result, OperationLog.Result.FAILED)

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

        # 两个请求都到达后才允许成功。改回串行时，这个用例会失败。
        both_requests = Barrier(2, timeout=3)

        def read_stock(**kwargs):
            both_requests.wait()
            return adapter.get_stock.return_value

        def read_product(**kwargs):
            both_requests.wait()
            return adapter.get_product_detail.return_value

        adapter.get_stock.side_effect = read_stock
        adapter.get_product_detail.side_effect = read_product
        response = self.client.get(self.live_product_url, {"source_id": self.source.pk, "external_sku": "SKU-A"})
        self.assertEqual(response.status_code, 200)
        data = response.json()["data"]
        self.assertEqual(data["stock"]["warehouse_code"], "WH-1")
        self.assertEqual(data["product"]["external_sku"], "SKU-A")
        self.assertEqual(data["product"]["images"], ["https://images.example.test/sku-a.jpg"])
        self.assertEqual(data["product"]["specifications"]["weight"], "1.2")
        self.assertIsNone(data["product"]["specifications"]["width"])
        adapter.get_product_detail.assert_called_once_with(external_sku="SKU-A")
        adapter.get_stock.assert_called_with(
            warehouse_code="WH-1", external_sku="SKU-A", page=1, page_size=100, include_images=False,
        )

    @patch("apps.inventory.services.live_stock.get_adapter")
    def test_live_queries_return_erp_errors(self, get_adapter):
        adapter = get_adapter.return_value
        adapter.account_fingerprint = "test-account"
        adapter.get_product_detail.return_value = ProductDetail("SKU-A", name="商品 A")
        adapter.get_stock.side_effect = ERPConnectionError("erp_timeout", "请求超时", status_code=504)
        for url in (self.live_stock_url, self.live_product_url):
            with self.subTest(url=url):
                response = self.client.get(url, {"source_id": self.source.pk, "external_sku": "SKU-A"})
                self.assertEqual(response.status_code, 504)
                self.assertEqual(response.json()["message"], "请求超时")
                self.assertIsNone(response.json()["data"])

        adapter.get_stock.side_effect = ERPConnectionError("erp_stock_access_denied", "无权限")
        denied = self.client.get(self.live_stock_url, {"source_id": self.source.pk})
        self.assertEqual(denied.status_code, 502)
        self.assertIsNone(denied.json()["data"])

        adapter.get_product_detail.side_effect = ERPConnectionError(
            "erp_product_not_found", "ERP 商品不存在。", status_code=404,
        )
        detail = self.client.get(self.live_product_url, {"source_id": self.source.pk, "external_sku": "SKU-A"})
        self.assertEqual(detail.status_code, 404)
        self.assertEqual(detail.json()["errors"]["code"], "erp_product_not_found")

    @patch("apps.inventory.services.live_stock.get_adapter")
    def test_product_detail_rechecks_warehouse_after_reading_product_and_stock(self, get_adapter):
        adapter = get_adapter.return_value
        adapter.account_fingerprint = "test-account"
        adapter.get_stock.return_value = StockPage(items=(), count=0)

        def read_product(*, external_sku):
            InventoryStockSource.objects.filter(pk=self.source.pk).update(is_active=False)
            return ProductDetail(external_sku)

        adapter.get_product_detail.side_effect = read_product
        response = self.client.get(self.live_product_url, {"source_id": self.source.pk, "external_sku": "SKU-A"})

        self.assertEqual(response.status_code, 409)
        self.assertIsNone(response.json()["data"])
        self.assertEqual(response.json()["errors"]["code"], "inventory_live_scope_changed")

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
        duplicate = self.client.post(self.settings_url, payload, format="json")
        self.assertEqual(duplicate.status_code, 409)
        self.assertEqual(duplicate.json()["errors"]["code"], "inventory_stock_source_conflict")
        log = OperationLog.objects.get(action="inventory_stock_sources.create")
        self.assertEqual(log.target_id, str(source["id"]))
        self.assertEqual(log.changes["connection_id"], connection.pk)
        self.assertIn("登记了仓库来源", log.summary)

    def test_settings_binding_updates_site_and_writes_log(self):
        self.grant_settings_permission("inventory.manage_connections")
        site = InventorySite.objects.create(
            provider=self.provider, code="th", name="泰国站", country_code="TH",
        )
        url = f"{self.settings_url}{self.source.pk}/"
        response = self.client.patch(url, {"site_id": site.pk}, format="json")
        self.assertEqual(response.status_code, 200, response.json())
        self.assertEqual(response.json()["data"]["site_id"], site.pk)
        self.assertEqual(response.json()["data"]["external_site_code"], "TH")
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
