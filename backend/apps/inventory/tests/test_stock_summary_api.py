"""
-*- coding: utf-8 -*-
@File  : test_stock_summary_api.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 检查跨仓库存的合计、缺失值和来源覆盖情况
"""

from datetime import timedelta
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.utils import timezone
from openpyxl import load_workbook
from rest_framework.test import APIClient, APITestCase

from apps.audit.models import OperationLog
from apps.overseas_warehouse.providers.contracts.errors import ERPConnectionError
from apps.inventory.models import (
    InventoryProductMapping,
    InventoryStockRecord,
    InventoryStockSnapshot,
    InventorySummaryDataset,
)
from apps.overseas_warehouse.models import (
    InventoryConnection,
    InventoryProvider,
    InventorySite,
    InventoryStockSource,
)
from apps.inventory.services.stock_scope import stock_scope_fingerprint
from apps.products.models import Product
from apps.rbac.models import Permission, Role


class StockSummaryApiTests(APITestCase):
    url = "/api/inventory/stock-summary/"
    datasets_url = f"{url}datasets/"

    def setUp(self):
        self.role = Role.objects.create(code="inventory_summary", name="库存查询")
        user_model = get_user_model()
        self.user = user_model.objects.create(
            username="inventory_summary", status=user_model.Status.ACTIVE, role=self.role,
        )
        self.role.permissions.add(Permission.objects.create(code="inventory.view", name="查看库存"))
        self.client.force_authenticate(self.user)
        self.provider = InventoryProvider.objects.create(code="yuancang", name="元仓")
        self.site = self.create_site("th", "TH")
        self.connection = self.create_connection("main")
        self.product = Product.objects.create(sku="INTERNAL", name_zh="内部商品", status=Product.Status.ACTIVE)
        self.map_product(self.site, self.connection, "SKU-A")
        self.first = self.create_source("WH-1")
        self.second = self.create_source("WH-2")
        self.adapter = Mock(account_fingerprint="current-account")
        adapter_patch = patch("apps.inventory.services.stock_summary.get_adapter", return_value=self.adapter)
        self.get_adapter = adapter_patch.start()
        self.addCleanup(adapter_patch.stop)
        dataset_adapter_patch = patch(
            "apps.inventory.services.summary_dataset.get_adapter", return_value=self.adapter,
        )
        dataset_adapter_patch.start()
        self.addCleanup(dataset_adapter_patch.stop)

    def create_site(self, code, country_code):
        return InventorySite.objects.create(
            provider=self.provider, code=code, name=code, country_code=country_code,
        )

    def create_connection(self, code):
        return InventoryConnection.objects.create(
            provider=self.provider, code=code, name=code, adapter="yuancang", credential_profile="default",
        )

    def map_product(self, site, connection, sku, product=None):
        return InventoryProductMapping.objects.create(
            site=site, connection=connection, product=product or self.product,
            account_fingerprint="current-account", external_sku=sku,
            external_sku_key=sha256(sku.encode()).hexdigest(),
        )

    def create_source(self, warehouse, *, site=None, connection=None):
        return InventoryStockSource.objects.create(
            connection=connection or self.connection, site=site or self.site, warehouse_code=warehouse,
        )

    def snapshot(self, source, *, account="current-account", fetched_at=None):
        return InventoryStockSnapshot.objects.create(
            source=source, fetched_at=fetched_at or timezone.now(),
            account_fingerprint=stock_scope_fingerprint(source, account),
        )

    def add_row(self, snapshot, *, sku="SKU-A", position=0, total="5", available="0", waiting="2"):
        return InventoryStockRecord.objects.create(
            snapshot=snapshot, external_sku=sku, position=position,
            total=Decimal(total) if total is not None else None,
            available=Decimal(available) if available is not None else None,
            waiting_for_shelf=Decimal(waiting) if waiting is not None else None,
        )

    def summary(self, **filters):
        response = self.client.get(self.url, filters)
        self.assertEqual(response.status_code, 200)
        return response.json()["data"]["results"][0]

    def test_sums_latest_scoped_snapshots_and_reports_time_range(self):
        earlier = timezone.now() - timedelta(hours=2)
        self.add_row(self.snapshot(self.first, fetched_at=earlier - timedelta(hours=1)), total="99")
        self.add_row(self.snapshot(self.first, fetched_at=earlier), total="5.25")
        self.add_row(self.snapshot(self.second, fetched_at=earlier + timedelta(hours=1)), total="7.75")
        self.add_row(self.snapshot(self.second, account="other-account"), total="500")
        result = self.summary(keyword="sku-a", site_id=self.site.pk, provider_id=self.provider.pk)
        self.assertEqual(result["data_status"], "complete")
        self.assertEqual(result["totals"], {
            "total": "13.00000000", "available": "0.00000000", "waiting_for_shelf": "4.00000000",
        })
        self.assertEqual(result["metric_source_counts"], {
            "total": 2, "available": 2, "waiting_for_shelf": 2,
        })
        self.assertEqual(result["matched_source_count"], 2)
        self.assertNotEqual(result["oldest_fetched_at"], result["newest_fetched_at"])
        self.get_adapter.assert_called_once()
        self.adapter.read_warehouse_stock.assert_not_called()

    def test_missing_metrics_and_missing_warehouse_are_not_zero(self):
        saved = self.snapshot(self.first)
        self.add_row(saved, total=None, waiting=None)
        self.add_row(self.snapshot(self.second), sku="sku-a", total="20")
        result = self.summary()
        self.assertEqual(result["data_status"], "partial")
        self.assertEqual(result["expected_source_count"], 2)
        self.assertEqual(result["matched_source_count"], 1)
        self.assertEqual(result["totals"], {
            "total": None, "available": "0.00000000", "waiting_for_shelf": None,
        })

    def test_duplicate_rows_and_duplicated_same_account_warehouse_are_excluded(self):
        saved = self.snapshot(self.first)
        self.add_row(saved, total="10")
        self.add_row(saved, position=1, total="20")
        self.add_row(self.snapshot(self.second), total="3")
        summary = self.summary()
        self.assertEqual(summary["data_status"], "partial")
        self.assertEqual(summary["ambiguous_source_count"], 1)
        self.assertEqual(summary["totals"]["total"], "3.00000000")

        site = self.create_site("my", "MY")
        another_connection = self.create_connection("duplicate")
        self.map_product(site, another_connection, "SKU-B")
        duplicate = self.create_source("WH-2", site=site, connection=another_connection)
        self.add_row(self.snapshot(duplicate), sku="SKU-B", total="3")
        summary = self.summary()
        self.assertEqual(summary["data_status"], "no_data")
        self.assertEqual(summary["ambiguous_source_count"], 3)
        self.assertIsNone(summary["totals"]["total"])

    def test_reconfigured_account_or_missing_credentials_produces_no_data(self):
        self.add_row(self.snapshot(self.first))
        self.adapter.account_fingerprint = "switched-account"
        self.add_row(self.snapshot(self.first), total="50")
        self.assertEqual(self.summary()["data_status"], "no_data")
        self.get_adapter.side_effect = ERPConnectionError("erp_configuration_missing", "未配置")
        self.assertIsNone(self.summary()["totals"]["available"])

    def test_permission_and_product_pagination(self):
        another = Product.objects.create(sku="Z-SKU", name_zh="其他商品")
        self.map_product(self.site, self.connection, "SKU-Z", another)
        self.assertEqual(self.summary(page=2, page_size=1)["product_id"], another.pk)
        self.assertEqual(APIClient().get(self.url).status_code, 401)
        self.role.permissions.clear()
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def create_dataset(self, filters=None):
        response = self.client.post(self.datasets_url, filters or {}, format="json")
        self.assertEqual(response.status_code, 201)
        return response.json()["data"]

    def test_summary_status_requires_available_coverage_and_freezes_fallback_in_dataset(self):
        first = self.snapshot(self.first)
        self.add_row(first, available="2")
        self.assertEqual(self.summary(low_stock_threshold="5")["availability_status"], "unknown")
        first.last_fallback_at = timezone.now()
        first.save(update_fields=["last_fallback_at"])
        self.add_row(self.snapshot(self.second), available="0")
        live = self.summary(low_stock_threshold="5")
        self.assertEqual(live["availability_status"], "low_stock")
        self.assertEqual(live["fallback_source_count"], 1)

        metadata = self.create_dataset({"low_stock_threshold": "5", "availability_status": "low_stock"})
        self.assertEqual(metadata["count"], 1)
        self.assertEqual(metadata["filters"]["low_stock_threshold"], "5.00000000")
        self.add_row(self.snapshot(self.first), available="5")
        current = self.summary(low_stock_threshold="5")
        self.assertEqual(current["availability_status"], "available")
        self.assertEqual(current["fallback_source_count"], 0)
        frozen = self.client.get(f"{self.datasets_url}{metadata['dataset_id']}/").json()["data"]
        self.assertEqual(frozen["results"][0]["availability_status"], "low_stock")
        self.assertEqual(frozen["results"][0]["fallback_source_count"], 1)

        self.assertEqual(self.create_dataset({
            "low_stock_threshold": "5", "availability_status": "low_stock",
        })["count"], 0)
        response = self.client.post(self.datasets_url, {"availability_status": "low_stock"}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_dataset_freezes_snapshot_mapping_and_product_details_between_pages(self):
        old_snapshot = self.snapshot(self.first)
        self.add_row(old_snapshot, total="6")
        another = Product.objects.create(sku="Z-SKU", name_zh="第二个商品")
        old_mapping = self.map_product(self.site, self.connection, "SKU-Z", another)
        self.add_row(old_snapshot, sku="SKU-Z", position=1, total="3")
        metadata = self.create_dataset({"site_id": self.site.pk})
        self.assertEqual(metadata["count"], 2)
        dataset_url = f"{self.datasets_url}{metadata['dataset_id']}/"
        response = self.client.get(dataset_url, {"page_size": 1})
        self.assertEqual(response.status_code, 200, response.json())
        first = response.json()["data"]
        self.assertEqual(first["dataset"], metadata)
        self.assertEqual(first["results"][0]["totals"]["total"], "6.00000000")

        self.add_row(self.snapshot(self.first), total="500")
        old_mapping.delete()
        another.name_zh = "改名后的商品"
        another.save(update_fields=["name_zh"])
        second = self.client.get(dataset_url, {"page": 2, "page_size": 1}).json()["data"]
        self.assertEqual(second["results"][0]["product_name"], "第二个商品")
        self.assertEqual(second["results"][0]["totals"]["total"], "3.00000000")
        self.assertEqual(self.summary()["totals"]["total"], "500.00000000")

        dataset = InventorySummaryDataset.objects.get(pk=metadata["dataset_id"])
        self.assertEqual(dataset.source_versions[0]["snapshot_id"], old_snapshot.pk)
        self.assertEqual([row["external_sku"] for row in dataset.mapping_versions], ["SKU-A", "SKU-Z"])
        self.assertNotIn("source_versions", second["dataset"])
        self.adapter.read_warehouse_stock.assert_not_called()

    def test_dataset_requires_owner_current_permission_and_non_expired_record(self):
        metadata = self.create_dataset()
        url = f"{self.datasets_url}{metadata['dataset_id']}/"
        user_model = get_user_model()
        other = user_model.objects.create(
            username="other_reader", status=user_model.Status.ACTIVE, role=self.role,
        )
        self.client.force_authenticate(other)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_authenticate(self.user)
        self.role.permissions.clear()
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.post(self.datasets_url, {}, format="json").status_code, 403)
        self.role.permissions.add(Permission.objects.get(code="inventory.view"))
        InventorySummaryDataset.objects.filter(pk=metadata["dataset_id"]).update(
            expires_at=timezone.now() - timedelta(seconds=1),
        )
        self.assertEqual(self.client.get(url).status_code, 404)
        self.create_dataset()
        self.assertFalse(InventorySummaryDataset.objects.filter(pk=metadata["dataset_id"]).exists())

    def test_dataset_stops_serving_after_account_changes(self):
        self.add_row(self.snapshot(self.first))
        metadata = self.create_dataset()
        self.adapter.account_fingerprint = "new-account"
        response = self.client.get(f"{self.datasets_url}{metadata['dataset_id']}/")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["errors"]["code"], "inventory_dataset_scope_changed")
        self.assertIsNone(response.json()["data"])

    def test_dataset_rejects_unsupported_filters_and_enforces_limits(self):
        self.assertEqual(
            self.client.post(self.datasets_url, {"page": 1}, format="json").status_code, 400,
        )
        with patch("apps.inventory.services.summary_dataset.MAX_PRODUCTS", 0):
            self.assertEqual(self.client.post(self.datasets_url, {}, format="json").status_code, 400)
        with patch("apps.inventory.services.summary_dataset.MAX_SOURCES", 1):
            self.assertEqual(self.client.post(self.datasets_url, {}, format="json").status_code, 400)
        self.assertFalse(InventorySummaryDataset.objects.exists())
        self.create_dataset()
        with patch("apps.inventory.services.summary_dataset.MAX_ACTIVE_DATASETS", 1):
            self.assertEqual(self.client.post(self.datasets_url, {}, format="json").status_code, 429)

    def grant_export_permission(self):
        permission = Permission.objects.create(code="inventory.export_excel", name="导出库存 Excel")
        self.role.permissions.add(permission)

    def test_export_keeps_saved_order_values_and_times_in_readable_xlsx(self):
        self.grant_export_permission()
        self.product.name_zh = "=1+1"
        self.product.save(update_fields=["name_zh"])
        second_product = Product.objects.create(sku="Z-SKU", name_zh="第二个商品")
        self.map_product(self.site, self.connection, "SKU-Z", second_product)
        saved = self.snapshot(self.first)
        self.add_row(saved, total="1234567890.12345678", waiting=None)
        self.add_row(saved, sku="SKU-Z", position=1, total="3")
        metadata = self.create_dataset()
        dataset_url = f"{self.datasets_url}{metadata['dataset_id']}/"
        first_page = self.client.get(dataset_url, {"page_size": 1}).json()["data"]["results"][0]
        self.add_row(self.snapshot(self.first), total="500")
        self.product.name_zh = "改名后的商品"
        self.product.save(update_fields=["name_zh"])

        response = self.client.post(f"{dataset_url}export/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response["Content-Type"],
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        self.assertIn(f"inventory-summary-{metadata['dataset_id']}.xlsx", response["Content-Disposition"])
        self.assertEqual(response["X-Export-Version"], "inventory-summary-export-v2")
        workbook = load_workbook(BytesIO(response.content))
        try:
            sheet = workbook["跨仓库存汇总"]
            self.assertEqual(sheet.max_row, 3)
            self.assertEqual(sheet["B2"].value, first_page["product_sku"])
            self.assertEqual(sheet["C2"].value, "=1+1")
            self.assertEqual(sheet["C2"].data_type, "s")
            self.assertEqual(sheet["F2"].value, first_page["totals"]["total"])
            self.assertEqual(sheet["G2"].value, "0.00000000")
            self.assertIsNone(sheet["H2"].value)
            self.assertEqual(sheet["P2"].value, first_page["oldest_fetched_at"])
            self.assertEqual(sheet["B3"].value, "Z-SKU")
            self.assertEqual(workbook["数据集信息"]["B2"].value, metadata["dataset_id"])
        finally:
            workbook.close()
        log = OperationLog.objects.get(module="inventory", action="inventory.export_excel")
        self.assertEqual(log.summary, "导出了跨仓库存 Excel")
        self.assertEqual(log.target_id, metadata["dataset_id"])
        self.assertEqual(log.changes, {"exported_count": 2})
        self.adapter.read_warehouse_stock.assert_not_called()

    def test_export_checks_both_permissions_and_dataset_owner(self):
        metadata = self.create_dataset()
        url = f"{self.datasets_url}{metadata['dataset_id']}/export/"
        self.assertEqual(APIClient().post(url).status_code, 401)
        self.assertEqual(self.client.post(url).status_code, 403)
        log = OperationLog.objects.get(module="rbac", action="inventory.export_excel")
        self.assertEqual(log.target_id, metadata["dataset_id"])
        self.assertEqual(log.failure_code, "rbac_permission_denied")

        self.grant_export_permission()
        view_permission = Permission.objects.get(code="inventory.view")
        self.role.permissions.remove(view_permission)
        self.assertEqual(self.client.post(url).status_code, 403)
        self.role.permissions.add(view_permission)
        user_model = get_user_model()
        other = user_model.objects.create(
            username="other_exporter", status=user_model.Status.ACTIVE, role=self.role,
        )
        self.client.force_authenticate(other)
        self.assertEqual(self.client.post(url).status_code, 404)
        self.assertFalse(OperationLog.objects.filter(module="inventory", action="inventory.export_excel").exists())

    def test_summary_export_selects_saved_products_and_custom_columns(self):
        self.grant_export_permission()
        other = Product.objects.create(sku="Z-SKU", name_zh="第二个商品")
        self.map_product(self.site, self.connection, "SKU-Z", other)
        snapshot = self.snapshot(self.first)
        self.add_row(snapshot, total="6")
        self.add_row(snapshot, sku="SKU-Z", total="3", position=1)
        metadata = self.create_dataset()
        url = f"{self.datasets_url}{metadata['dataset_id']}/export/"
        self.add_row(self.snapshot(self.first), total="500")
        response = self.client.post(url, {
            "product_ids": [other.pk, self.product.pk], "fields": ["totals.total", "product_sku"],
        }, format="json")
        self.assertEqual(response.status_code, 200)
        workbook = load_workbook(BytesIO(response.content))
        try:
            self.assertEqual(list(workbook["跨仓库存汇总"].values), [
                ("总库存", "内部 SKU"), ("3.00000000", "Z-SKU"), ("6.00000000", "INTERNAL"),
            ])
        finally:
            workbook.close()
        log = OperationLog.objects.get(action="inventory.export_excel", target_id=metadata["dataset_id"])
        self.assertEqual(log.changes, {
            "exported_count": 2, "selected_only": True, "exported_fields": ["totals.total", "product_sku"],
        })

        missing = Product.objects.create(sku="OUTSIDE", name_zh="不在数据集")
        response = self.client.post(url, {"product_ids": [self.product.pk, missing.pk]}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["errors"]["code"], "inventory_stock_export_selection_unavailable")
        self.assertEqual(self.client.post(url, {"fields": ["unknown_column"]}, format="json").status_code, 400)
        self.assertEqual(self.client.post(url, {"product_ids": []}, format="json").status_code, 400)

    def test_export_rejects_changed_scope_and_expired_dataset(self):
        self.grant_export_permission()
        self.add_row(self.snapshot(self.first))
        metadata = self.create_dataset()
        url = f"{self.datasets_url}{metadata['dataset_id']}/export/"
        self.adapter.account_fingerprint = "new-account"
        response = self.client.post(url)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["errors"]["code"], "inventory_dataset_scope_changed")

        InventorySummaryDataset.objects.filter(pk=metadata["dataset_id"]).update(
            expires_at=timezone.now() - timedelta(seconds=1),
        )
        self.assertEqual(self.client.post(url).status_code, 404)
        self.assertFalse(OperationLog.objects.filter(module="inventory", action="inventory.export_excel").exists())
