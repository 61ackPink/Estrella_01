"""
-*- coding: utf-8 -*-
@File  : test_warehouse_sync_preview.py
@Author: 61ackPink
@Time  : 2026/11/28
@Desc  : 检查仓库同步预览和账号边界
"""

from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.audit.models import OperationLog
from apps.overseas_warehouse.providers.contracts.errors import ERPConnectionError
from apps.overseas_warehouse.providers.contracts.warehouse import WarehouseRecord
from apps.inventory.models import InventoryStockSnapshot
from apps.overseas_warehouse.models import (
    InventoryConnection,
    InventoryProvider,
    InventorySite,
    InventoryStockSource,
)
from apps.rbac.models import Permission, Role


class WarehouseSyncPreviewTests(APITestCase):
    def setUp(self):
        self.provider = InventoryProvider.objects.create(code="yuancang", name="元仓")
        self.connection = InventoryConnection.objects.create(
            provider=self.provider, code="main", name="主账号",
            adapter="yuancang", credential_profile="default",
        )
        self.site = InventorySite.objects.create(
            provider=self.provider, code="th", name="泰国站", country_code="TH",
        )
        role = Role.objects.create(code="warehouse_preview", name="仓库预览")
        self.permission = Permission.objects.create(code="inventory.manage_connections", name="管理连接")
        role.permissions.add(self.permission)
        user_model = get_user_model()
        self.user = user_model.objects.create(username="warehouse_preview", status=user_model.Status.ACTIVE, role=role)
        self.client.force_authenticate(self.user)
        self.url = f"/api/inventory/connections/{self.connection.pk}/warehouse-sync/preview/"
        self.confirm_url = self.url.replace("/preview/", "/confirm/")

    def source(self, code, *, external_site_code="", site=None):
        return InventoryStockSource.objects.create(
            connection=self.connection, warehouse_code=code, site=site,
            external_site_code=external_site_code,
        )

    @patch("apps.overseas_warehouse.services.warehouse_sync.get_adapter")
    def test_preview_compares_only_selected_connection_and_does_not_write_sources(self, get_adapter):
        missing = self.source("OLD", external_site_code="TH", site=self.site)
        changed = self.source("MOVE", external_site_code="TH", site=self.site)
        self.source("UNBOUND")
        self.source("SAME", external_site_code="TH", site=self.site)
        self.source("CASE", external_site_code="TH", site=self.site)
        another_connection = InventoryConnection.objects.create(
            provider=self.provider, code="other", name="另一账号",
            adapter="yuancang", credential_profile="second",
        )
        InventoryStockSource.objects.create(connection=another_connection, warehouse_code="055")
        get_adapter.return_value.list_warehouses.return_value = (
            WarehouseRecord("055", "PH", "新仓"), WarehouseRecord("MOVE", "MY", "改绑仓"),
            WarehouseRecord("UNBOUND", "TH", "旧仓"), WarehouseRecord("SAME", "TH", "同站点仓"),
            WarehouseRecord("case", "TH", "需核对编码"),
        )
        get_adapter.return_value.account_fingerprint = "test-account"

        response = self.client.post(self.url)

        self.assertEqual(response.status_code, 200, response.json())
        data = response.json()["data"]
        self.assertEqual(data["summary"], {
            "new": 1, "missing": 1, "site_changed": 1,
            "site_unbound": 1, "code_mismatch": 1, "unchanged": 1, "inactive": 0,
        })
        rows = {row["status"]: row for row in data["warehouses"]}
        self.assertEqual(rows["new"]["group_site_code"], "PH")
        self.assertIsNone(rows["new"]["source_id"])
        self.assertEqual(rows["missing"]["source_id"], missing.pk)
        self.assertIsNone(rows["missing"]["erp_site_code"])
        self.assertEqual(rows["site_changed"]["source_id"], changed.pk)
        self.assertEqual(rows["site_changed"]["current_external_site_code"], "TH")
        self.assertEqual(rows["site_changed"]["erp_site_code"], "MY")
        self.assertEqual(rows["code_mismatch"]["current_warehouse_code"], "CASE")
        changed.refresh_from_db()
        self.assertEqual(changed.external_site_code, "TH")
        self.assertEqual(InventoryStockSource.objects.count(), 6)
        get_adapter.return_value.list_warehouses.assert_called_once_with()
        log = OperationLog.objects.get(action="inventory_connections.warehouse_sync_preview")
        self.assertEqual(log.changes, {"erp_warehouse_count": 5, "preview_counts": data["summary"]})

    @patch("apps.overseas_warehouse.services.warehouse_sync.get_adapter")
    def test_erp_failure_and_connection_change_do_not_return_a_preview(self, get_adapter):
        adapter = get_adapter.return_value
        adapter.list_warehouses.side_effect = ERPConnectionError("erp_invalid_response", "ERP 数据不完整。")
        response = self.client.post(self.url)
        self.assertEqual(response.status_code, 502)
        self.assertIsNone(response.json()["data"])

        def change_connection():
            InventoryConnection.objects.filter(pk=self.connection.pk).update(credential_profile="another")
            return ()

        adapter.list_warehouses.side_effect = change_connection
        response = self.client.post(self.url)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["errors"]["code"], "inventory_warehouse_preview_connection_changed")
        self.assertEqual(
            set(OperationLog.objects.filter(action="inventory_connections.warehouse_sync_preview").values_list(
                "result", flat=True,
            )),
            {OperationLog.Result.FAILED},
        )

    @patch("apps.overseas_warehouse.services.warehouse_sync.get_adapter")
    def test_requires_manage_permission_and_enabled_connection(self, get_adapter):
        self.user.role.permissions.remove(self.permission)
        self.assertEqual(self.client.post(self.url).status_code, 403)
        self.user.role.permissions.add(self.permission)
        self.assertEqual(self.client.post(self.url, {"provider_id": 1}).status_code, 400)
        self.connection.is_active = False
        self.connection.save(update_fields=["is_active"])
        self.assertEqual(self.client.post(self.url).status_code, 409)
        get_adapter.assert_not_called()

    @patch("apps.overseas_warehouse.services.warehouse_sync.get_adapter")
    def test_confirm_applies_explicit_changes_and_keeps_old_stock(self, get_adapter):
        adapter = get_adapter.return_value
        adapter.account_fingerprint = "test-account"
        adapter.list_warehouses.return_value = (WarehouseRecord("055", "MY", "新仓"), WarehouseRecord("MOVE", "MY", "改绑仓"))
        old = self.source("OLD", external_site_code="TH", site=self.site)
        moved = self.source("MOVE", external_site_code="TH", site=self.site)
        past = InventoryStockSnapshot.objects.create(source=old, fetched_at=timezone.now())
        target_site = InventorySite.objects.create(provider=self.provider, code="my", name="马来站", country_code="MY")
        token = self.client.post(self.url).json()["data"]["preview_token"]
        payload = {"preview_token": token, "actions": [
            {"warehouse_code": "055", "action": "register", "site_id": target_site.pk},
            {"warehouse_code": "OLD", "action": "disable"},
            {"warehouse_code": "MOVE", "action": "bind_site", "site_id": target_site.pk},
        ]}
        response = self.client.post(self.confirm_url, payload, format="json")
        self.assertEqual(response.status_code, 200, response.json())
        self.assertEqual([row["action"] for row in response.json()["data"]["applied"]], ["register", "disable", "bind_site"])
        old.refresh_from_db()
        moved.refresh_from_db()
        self.assertFalse(old.is_active)
        self.assertTrue(InventoryStockSnapshot.objects.filter(pk=past.pk).exists())
        self.assertEqual((moved.site_id, moved.external_site_code), (target_site.pk, "MY"))
        self.assertEqual(InventoryStockSource.objects.get(warehouse_code="055").external_site_code, "MY")
        self.assertEqual(OperationLog.objects.filter(
            action="inventory_connections.warehouse_sync_confirm", result=OperationLog.Result.SUCCESS,
        ).count(), 3)
        self.assertEqual(self.client.post(self.confirm_url, payload, format="json").status_code, 409)

    @patch("apps.overseas_warehouse.services.warehouse_sync.get_adapter")
    def test_confirm_rejects_stale_erp_data_and_rolls_back_invalid_batch(self, get_adapter):
        adapter = get_adapter.return_value
        adapter.account_fingerprint = "test-account"
        adapter.list_warehouses.return_value = (WarehouseRecord("055", "TH", "新仓"),)
        token = self.client.post(self.url).json()["data"]["preview_token"]
        original = {"warehouse_code": "055", "action": "register", "site_id": self.site.pk}
        response = self.client.post(self.confirm_url, {"preview_token": token, "actions": [
            original, {"warehouse_code": "UNKNOWN", "action": "disable"},
        ]}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(InventoryStockSource.objects.exists())
        adapter.list_warehouses.return_value = (WarehouseRecord("055", "MY", "新仓"),)
        response = self.client.post(self.confirm_url, {"preview_token": token, "actions": [original]}, format="json")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["errors"]["code"], "inventory_warehouse_sync_stale_preview")
        self.assertFalse(InventoryStockSource.objects.exists())

    @patch("apps.overseas_warehouse.services.warehouse_sync.get_adapter")
    def test_confirm_rejects_another_user_and_reenables_returned_warehouse(self, get_adapter):
        adapter = get_adapter.return_value
        adapter.account_fingerprint = "test-account"
        adapter.list_warehouses.return_value = (WarehouseRecord("055", "TH", "原仓"),)
        source = self.source("055", external_site_code="TH", site=self.site)
        source.is_active = False
        source.save(update_fields=["is_active"])
        data = self.client.post(self.url).json()["data"]
        self.assertEqual(data["warehouses"][0]["status"], "inactive")
        payload = {"preview_token": data["preview_token"], "actions": [{"warehouse_code": "055", "action": "enable"}]}
        user_model = get_user_model()
        other = user_model.objects.create(username="warehouse_second", status=user_model.Status.ACTIVE, role=self.user.role)
        self.client.force_authenticate(other)
        self.assertEqual(self.client.post(self.confirm_url, payload, format="json").status_code, 409)
        self.client.force_authenticate(self.user)
        self.assertEqual(self.client.post(self.confirm_url, payload, format="json").status_code, 200)
        source.refresh_from_db()
        self.assertTrue(source.is_active)
