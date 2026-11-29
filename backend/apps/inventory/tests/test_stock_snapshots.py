"""
-*- coding: utf-8 -*-
@File  : test_stock_snapshots.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 检查库存来源的归属、快照排序和明细保留
"""

from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.test import TestCase
from django.utils import timezone

from apps.inventory.models import InventoryStockRecord, InventoryStockSnapshot
from apps.overseas_warehouse.models import (
    InventoryConnection,
    InventoryProvider,
    InventorySite,
    InventoryStockSource,
)


class InventoryStockSnapshotTests(TestCase):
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

    def test_snapshot_history_orders_by_data_time_and_protects_source(self):
        time = timezone.now()
        newest = InventoryStockSnapshot.objects.create(source=self.source, fetched_at=time)
        InventoryStockSnapshot.objects.create(
            source=self.source, fetched_at=time - timedelta(minutes=1),
        )
        self.assertEqual(self.source.snapshots.first(), newest)
        with self.assertRaises(ProtectedError):
            self.source.delete()
        with self.assertRaises(ProtectedError):
            self.connection.delete()

    def test_snapshot_keeps_repeated_skus_and_distinguishes_zero_from_missing(self):
        snapshot = InventoryStockSnapshot.objects.create(source=self.source, fetched_at=timezone.now())
        InventoryStockRecord.objects.create(
            snapshot=snapshot, position=1, external_sku="SKU-1", external_site_code="TH",
            available=Decimal("1.23456789"),
        )
        InventoryStockRecord.objects.create(
            snapshot=snapshot, position=0, external_sku="SKU-1", total=Decimal("0"),
        )
        first, second = snapshot.records.all()
        self.assertEqual(first.total, Decimal("0"))
        self.assertIsNone(second.total)
        self.assertEqual(second.available, Decimal("1.23456789"))
        self.assertEqual(second.external_site_code, "TH")
        with self.assertRaises(IntegrityError), transaction.atomic():
            InventoryStockRecord.objects.create(snapshot=snapshot, position=0, external_sku="SKU-2")
