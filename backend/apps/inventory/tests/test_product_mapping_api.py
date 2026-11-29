"""
-*- coding: utf-8 -*-
@File  : test_product_mapping_api.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 检查 SKU 关联、改绑、解除和账号范围
"""

from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.db.models.deletion import ProtectedError
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.audit.models import OperationLog
from apps.inventory.models import (
    InventoryProductMapping,
    InventoryStockRecord,
    InventoryStockSnapshot,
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


class ProductMappingApiTests(APITestCase):
    url = "/api/inventory/product-mappings/"

    def setUp(self):
        user_model = get_user_model()
        self.role = Role.objects.create(code="inventory_mapping", name="库存映射管理员")
        self.user = user_model.objects.create(
            username="inventory_mapper", status=user_model.Status.ACTIVE, role=self.role,
        )
        read = Permission.objects.create(code="inventory.view", name="查看库存")
        self.write = Permission.objects.create(code="inventory.manage_mappings", name="维护库存映射")
        self.role.permissions.add(read, self.write)
        self.client.force_authenticate(self.user)

        provider = InventoryProvider.objects.create(code="yuancang", name="元仓")
        self.site = InventorySite.objects.create(
            provider=provider, code="th", name="泰国站", country_code="TH",
        )
        self.connection = InventoryConnection.objects.create(
            provider=provider, code="main", name="主账号", adapter="yuancang",
            credential_profile="default",
        )
        self.source = InventoryStockSource.objects.create(
            connection=self.connection, site=self.site, warehouse_code="WH-1",
        )
        self.adapter = Mock(account_fingerprint="test-account")
        for path in (
            "apps.inventory.services.product_mapping.get_adapter",
            "apps.inventory.services.stock_refresh.get_adapter",
        ):
            adapter_patch = patch(path, return_value=self.adapter)
            adapter_patch.start()
            self.addCleanup(adapter_patch.stop)
        self.record = self.create_record("ERP-SKU")
        self.product = self.create_product("INTERNAL-1")

    def create_product(self, sku, status=Product.Status.ACTIVE):
        return Product.objects.create(sku=sku, status=status, name_zh="内部商品")

    def create_record(self, sku, *, source=None, account="test-account"):
        source = source or self.source
        snapshot = InventoryStockSnapshot.objects.create(
            source=source, fetched_at=timezone.now(),
            account_fingerprint=stock_scope_fingerprint(source, account),
        )
        return InventoryStockRecord.objects.create(snapshot=snapshot, position=0, external_sku=sku)

    def create_mapping(self, *, record=None, product=None, source=None):
        return self.client.post(self.url, {
            "source_id": (source or self.source).pk, "record_id": (record or self.record).pk,
            "product_id": (product or self.product).pk,
        }, format="json")

    def test_mapping_lifecycle_is_audited_and_protects_internal_product(self):
        created = self.create_mapping()
        self.assertEqual(created.status_code, 201)
        data = created.json()["data"]
        mapping_url = f"{self.url}{data['id']}/"
        self.assertEqual(data["external_sku"], "ERP-SKU")
        self.assertEqual(data["product_sku"], "INTERNAL-1")
        self.assertNotIn("account_fingerprint", data)
        with self.assertRaises(ProtectedError):
            self.product.delete()

        other = self.create_product("INTERNAL-2")
        self.assertEqual(
            self.client.patch(mapping_url, {"product_id": other.pk}, format="json").status_code, 200,
        )
        detail = self.client.get(mapping_url).json()["data"]
        self.assertEqual(detail["product_id"], other.pk)
        self.assertEqual(detail["external_sku"], "ERP-SKU")
        self.assertEqual(self.client.get(self.url, {"keyword": "internal-2"}).json()["data"]["count"], 1)
        self.site.is_active = False
        self.site.save()
        self.assertEqual(self.client.delete(mapping_url).status_code, 200)
        self.assertFalse(InventoryProductMapping.objects.exists())
        self.assertEqual(list(OperationLog.objects.order_by("id").values_list("action", flat=True)), [
            "inventory_mappings.create", "inventory_mappings.update", "inventory_mappings.delete",
        ])
        other.delete()

    def test_each_site_has_one_mapping_per_external_sku_and_per_product(self):
        other = self.create_product("INTERNAL-2")
        self.assertEqual(self.create_mapping().status_code, 201)
        self.assertEqual(self.create_mapping(product=other).status_code, 409)
        case_variant = self.create_record("erp-sku")
        self.assertEqual(self.create_mapping(record=case_variant).status_code, 409)
        self.assertEqual(self.create_mapping(record=case_variant, product=other).status_code, 201)

    def test_rejects_inactive_product_and_stock_outside_the_source_scope(self):
        draft = self.create_product("DRAFT", Product.Status.DRAFT)
        self.assertEqual(self.create_mapping(product=draft).status_code, 409)
        stale = self.create_record("ERP-SKU", account="old-account")
        self.assertEqual(self.create_mapping(record=stale).status_code, 404)
        other_source = InventoryStockSource.objects.create(
            connection=self.connection, site=self.site, warehouse_code="WH-2",
        )
        self.assertEqual(self.create_mapping(source=other_source).status_code, 404)
        self.source.site = None
        self.source.save()
        response = self.create_mapping()
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["errors"]["code"], "inventory_mapping_site_required")
        self.assertFalse(InventoryProductMapping.objects.exists())

    def test_write_permission_is_separate(self):
        mapping_pk = self.create_mapping().json()["data"]["id"]
        self.role.permissions.remove(self.write)
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.assertEqual(self.client.delete(f"{self.url}{mapping_pk}/").status_code, 403)
        self.assertTrue(OperationLog.objects.filter(
            result=OperationLog.Result.FAILED, action="inventory.manage_mappings",
            target_type="inventory_product_mapping", target_id=str(mapping_pk),
        ).exists())

    def test_failed_audit_rolls_back_mapping_creation(self):
        with patch("apps.inventory.services.product_mapping.create_operation_log", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.create_mapping()
        self.assertFalse(InventoryProductMapping.objects.exists())
