"""
-*- coding: utf-8 -*-
@File  : test_bundle_sync_service.py
@Author: 61ackPink
@Time  : 2026/12/03
@Desc  : 验证组合关系同步的新增、更新和回滚
"""

import os
from datetime import date
from unittest.mock import patch

from cryptography.fernet import Fernet
from django.db import IntegrityError
from django.test import TestCase
from django.utils import timezone

from apps.data_collectors.services.bundle_sync_service import sync_bundle_history
from apps.data_collectors.services.web_account_service import save_web_account
from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.models import BundleMapping
from apps.overseas_warehouse.services.connection_service import create_connection


COLLECT = "apps.data_collectors.services.bundle_sync_service.collect_bundle_history"


class BundleSyncServiceTests(TestCase):
    def setUp(self):
        """准备一个启用的连接和用临时密钥加密的网页账号。"""
        self.enterContext(patch.dict(os.environ, {"OVERSEAS_WAREHOUSE_CREDENTIAL_KEY": Fernet.generate_key().decode()}))
        self.connection = create_connection(provider_code="yc", name="测试连接", app_key="fixture-key", app_secret="fixture-secret")
        save_web_account(self.connection.pk, "fixture-user", "fixture-password")

    def sync(self, *rows):
        """
        用指定的采集结果验证真实数据库写入。

        Args:
            rows: 已转换好的模拟组合记录。

        Returns:
            同步服务统计。
        """
        collected = {"count": len(rows), "range_count": 1, "page_count": 1, "results": list(rows)}
        with patch(COLLECT, return_value=collected):
            return sync_bundle_history(self.connection.pk, end_date=date(2026, 12, 3))

    def test_sync_creates_updates_and_keeps_existing_records_outside_result(self):
        """按来源 ID 更新旧组合并替换子件，重复同步不会重建相同的子件。"""
        original = {
            "external_id": "42", "bundle_sku": "SET-042", "name": "原组合",
            "required_quantities": {"A": 2, "B": 3},
            "source_created_at": "2026-09-10 10:00:00", "source_updated_at": "2026-10-10 10:00:00",
        }
        other = {**original, "external_id": "43", "bundle_sku": "SET-043"}
        self.assertEqual(self.sync(original, other)["created_count"], 2)
        bundle = BundleMapping.objects.get(connection=self.connection, external_id="42")
        self.assertEqual(timezone.localtime(bundle.source_created_at).isoformat(), "2026-09-10T10:00:00+08:00")
        changed = {
            **original, "name": "修改后", "required_quantities": {"A": 4, "C": 1},
            "source_updated_at": "2026-12-03 10:00:00",
        }
        self.assertEqual(self.sync(changed)["updated_count"], 1)
        bundle.refresh_from_db()
        self.assertEqual(bundle.name, "修改后")
        self.assertEqual(timezone.localtime(bundle.source_updated_at).isoformat(), "2026-12-03T10:00:00+08:00")
        self.assertEqual(dict(bundle.items.values_list("customer_sku", "required_quantity")), {"A": 4, "C": 1})
        item_ids = set(bundle.items.values_list("id", flat=True))
        self.assertEqual(self.sync(changed)["unchanged_count"], 1)
        self.assertEqual(self.sync(original)["unchanged_count"], 1)
        self.assertEqual(set(bundle.items.values_list("id", flat=True)), item_ids)
        self.assertEqual(BundleMapping.objects.filter(connection=self.connection).count(), 2)

    def test_sync_backfills_images_and_preserves_them_when_fields_are_missing(self):
        """旧组合能补图，重复同步保留原样，缺字段和明确清空分别处理。"""
        row = {"external_id": "42", "bundle_sku": "SET-042", "name": "原组合", "required_quantities": {"A": 2}}
        bundle_image = "https://example.com/bundle.jpg"
        item_image = "https://example.com/item.jpg"
        with_images = {**row, "image_url": bundle_image, "item_image_urls": {"A": item_image}}
        self.assertEqual(self.sync(row)["created_count"], 1)
        self.assertEqual(self.sync(with_images)["updated_count"], 1)

        bundle = BundleMapping.objects.get(connection=self.connection)
        self.assertEqual(bundle.image_url, bundle_image)
        item = bundle.items.get()
        self.assertEqual(item.image_url, item_image)
        self.assertEqual(self.sync(with_images)["unchanged_count"], 1)
        self.assertEqual(bundle.items.get().pk, item.pk)

        self.assertEqual(self.sync({**row, "required_quantities": {"A": 3}})["updated_count"], 1)
        bundle.refresh_from_db()
        self.assertEqual(bundle.image_url, bundle_image)
        self.assertEqual(bundle.items.get().image_url, item_image)

        self.assertEqual(self.sync({**row, "image_url": None, "item_image_urls": {"A": None}})["updated_count"], 1)
        bundle.refresh_from_db()
        self.assertIsNone(bundle.image_url)
        self.assertIsNone(bundle.items.get().image_url)

    def test_sync_rolls_back_first_record_when_later_child_write_fails(self):
        """第二条子件写入失败时，第一条的修改也回滚。"""
        first = {"external_id": "42", "bundle_sku": "SET-042", "name": "原组合", "required_quantities": {"A": 2}}
        self.sync(first)
        second = {**first, "external_id": "43", "required_quantities": {"B": 0}}
        with self.assertRaises(IntegrityError):
            self.sync({**first, "name": "修改后", "required_quantities": {"A": 4}}, second)
        bundle = BundleMapping.objects.get(connection=self.connection)
        self.assertEqual(bundle.name, "原组合")
        self.assertEqual(dict(bundle.items.values_list("customer_sku", "required_quantity")), {"A": 2})

    def test_sync_rejects_results_when_web_account_changes(self):
        """采集过程中换网页账号时，旧账号返回的数据不能入库。"""
        def collect_then_replace(*_args, **_kwargs):
            """模拟采集回包前用户替换了网页账号。"""
            save_web_account(self.connection.pk, "next-user", "next-password")
            return {"count": 0, "range_count": 1, "page_count": 1, "results": []}

        with patch(COLLECT, side_effect=collect_then_replace), self.assertRaises(ConnectionServiceError) as error:
            sync_bundle_history(self.connection.pk, end_date=date(2026, 12, 3))
        self.assertEqual(error.exception.code, "connection_changed")
