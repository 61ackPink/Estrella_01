"""
-*- coding: utf-8 -*-
@File  : test_stock_source_models.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 检查仓库编号和站点归属
"""

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.test import TestCase
from apps.overseas_warehouse.models import (
    InventoryConnection,
    InventoryProvider,
    InventorySite,
    InventoryStockSource,
)


class StockSourceModelTests(TestCase):
    def setUp(self):
        self.provider = InventoryProvider.objects.create(code="yuancang", name="元仓")
        self.connection = self.create_connection("main")
        self.source = InventoryStockSource.objects.create(
            connection=self.connection,
            warehouse_code="WH-1",
        )

    def create_connection(self, code):
        return InventoryConnection.objects.create(
            provider=self.provider, code=code, name=code, adapter="yuancang",
            credential_profile="default",
        )

    def test_warehouse_code_is_unique_within_each_connection(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            InventoryStockSource.objects.create(connection=self.connection, warehouse_code="WH-1")
        second = InventoryStockSource.objects.create(
            connection=self.create_connection("second"), warehouse_code="WH-1",
        )
        self.assertNotEqual(second.pk, self.source.pk)

    def test_site_binding_checks_provider(self):
        site = InventorySite.objects.create(
            provider=self.provider, code="th", name="泰国站", country_code="TH",
        )
        self.source.site = site
        self.source.full_clean()
        self.source.save(update_fields=["site", "updated_at"])
        with self.assertRaises(ProtectedError):
            site.delete()
        another_provider = InventoryProvider.objects.create(code="other", name="其他 ERP")
        self.source.site = InventorySite.objects.create(
            provider=another_provider, code="th", name="其他服务商站点", country_code="TH",
        )
        with self.assertRaises(ValidationError) as error:
            self.source.full_clean()
        self.assertIn("site", error.exception.message_dict)

