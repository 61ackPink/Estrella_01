"""
-*- coding: utf-8 -*-
@File  : test_product_mapping_service.py
@Author: 61ackPink
@Time : 2026/12/15
@Desc : 验证海外仓商品关联、站点隔离及操作日志
"""

from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.audit.models import OperationLog
from apps.integrations.models import IntegrationConnection
from apps.integrations.warehouse.error import ProductQueryError
from apps.inventory.models import ProductMapping
from apps.inventory.services.product_mapping_service import (
    create_mapping, delete_mapping, get_mappings, update_mapping,
)
from apps.products.models import Product
from apps.users.models import User
from apps.warehouse.models import Warehouse


class ProductMappingServiceTests(TestCase):
    def setUp(self):
        self.operator = User.objects.create(username="mapping_operator")
        self.connection = IntegrationConnection.objects.create(
            name="元仓测试连接", provider_code="yc", credential_ciphertext="test",
        )
        self.warehouse = Warehouse.objects.create(connection=self.connection, warehouse_code="055", site_code="TH")
        self.other = Warehouse.objects.create(connection=self.connection, warehouse_code="056", site_code="VN")
        self.first = Product.objects.create(sku="P001", name_zh="商品一", status=Product.Status.ACTIVE)
        self.second = Product.objects.create(sku="P002", name_zh="商品二", status=Product.Status.ACTIVE)
        self.scope = {"connection_id": self.connection.pk, "warehouse_id": self.warehouse.pk}
        products = patch("apps.inventory.services.product_mapping_service.get_products")
        self.fetch = products.start()
        self.addCleanup(products.stop)
        self.fetch.return_value = self.connection, {"results": [{"product_sku": "A"}, {"product_sku": "B"}]}

    def create(self, sku="A", **kwargs):
        return create_mapping(
            **{**self.scope, "product_id": self.first.pk, "operator": self.operator, **kwargs}, product_sku=sku,
        )

    def test_create_update_and_delete_log(self):
        mapping = self.create(" A ")
        self.assertEqual(mapping.product_sku, "A")
        args = {**self.scope, "mapping_id": mapping.pk, "product_id": self.second.pk}
        updated = update_mapping(**args)
        self.assertEqual(updated.created_by_id, self.operator.pk)
        self.assertEqual(updated.product_id, self.second.pk)
        self.assertEqual(OperationLog.objects.latest("pk").changes["internal_sku"], {"before": "P001", "after": "P002"})
        update_mapping(**args)
        self.fetch.reset_mock()
        delete_mapping(connection_id=self.connection.pk, mapping_id=mapping.pk)
        self.fetch.assert_not_called()
        self.assertFalse(ProductMapping.objects.exists())
        self.assertEqual(list(OperationLog.objects.order_by("pk").values_list("action", flat=True)), [
            "inventory.product_mapping.create", "inventory.product_mapping.update", "inventory.product_mapping.delete",
        ])

    def test_duplicate_and_site_isolation(self):
        mapping = self.create()
        for sku, product_id, code in [
            ("A", self.second.pk, "product_sku_already_mapped"),
            ("B", self.first.pk, "product_already_mapped"),
        ]:
            with self.assertRaises(ValidationError) as exc:
                self.create(sku, product_id=product_id)
            self.assertEqual(exc.exception.code, code)

        self.create(warehouse_id=self.other.pk)
        with self.assertRaises(ValidationError):
            update_mapping(connection_id=self.connection.pk, warehouse_id=self.other.pk,
                           mapping_id=mapping.pk, product_id=self.second.pk)
        with self.assertRaises(ValidationError):
            delete_mapping(connection_id=self.connection.pk + 1, mapping_id=mapping.pk)
        self.assertEqual(ProductMapping.objects.count(), 2)

    def test_batch_lookup_includes_products_in_one_query(self):
        self.create()
        self.create("B", product_id=self.second.pk)
        self.create(warehouse_id=self.other.pk, product_id=self.second.pk)
        with self.assertNumQueries(1):
            rows = get_mappings(connection_id=self.connection.pk, site_code="TH", product_skus=["A", "B", "C", "A"])
            self.assertEqual({sku: row.product.sku for sku, row in rows.items()}, {"A": "P001", "B": "P002"})
        with self.assertNumQueries(0):
            self.assertEqual(get_mappings(connection_id=self.connection.pk, site_code=None, product_skus=["A"]), {})
            self.assertEqual(get_mappings(connection_id=self.connection.pk, site_code="TH", product_skus=[]), {})

    def test_missing_sku_and_query_failure_do_not_create_mapping(self):
        with self.assertRaises(ValidationError):
            self.create(" ")
        self.fetch.assert_not_called()
        with self.assertRaises(ValidationError) as exc:
            self.create("UNKNOWN")
        self.assertEqual(exc.exception.code, "product_sku_not_found")
        self.fetch.side_effect = ProductQueryError("product_query_timeout")
        with self.assertRaises(ProductQueryError):
            self.create()
        self.assertFalse(ProductMapping.objects.exists())
        self.assertFalse(OperationLog.objects.exists())

    def test_changed_credentials_during_query_cancel_creation(self):
        def change_credentials(connection_id):
            IntegrationConnection.objects.filter(pk=connection_id).update(credential_ciphertext="changed")
            return self.fetch.return_value

        self.fetch.side_effect = change_credentials
        with self.assertRaises(ValidationError) as exc:
            self.create()
        self.assertEqual(exc.exception.code, "product_mapping_conflict")
        self.assertFalse(ProductMapping.objects.exists())

    def test_inactive_product_and_disabled_warehouse(self):
        self.first.status = Product.Status.DISABLED
        self.first.save()
        with self.assertRaises(ValidationError) as exc:
            self.create()
        self.assertEqual(exc.exception.code, "product_inactive")
        self.warehouse.is_enabled = False
        self.warehouse.save()
        with self.assertRaises(ValidationError) as exc:
            self.create()
        self.assertEqual(exc.exception.code, "warehouse_inactive")

    def test_audit_failure_rolls_back_changes(self):
        with patch("apps.inventory.services.product_mapping_service.create_operation_log", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.create()
        self.assertFalse(ProductMapping.objects.exists())
        mapping = self.create()
        with patch("apps.inventory.services.product_mapping_service.create_operation_log", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                update_mapping(**self.scope, mapping_id=mapping.pk, product_id=self.second.pk)
            with self.assertRaises(RuntimeError):
                delete_mapping(connection_id=self.connection.pk, mapping_id=mapping.pk)
        mapping.refresh_from_db()
        self.assertEqual(mapping.product_id, self.first.pk)
