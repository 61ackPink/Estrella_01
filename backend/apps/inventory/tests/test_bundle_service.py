"""验证组合入库的操作日志和事务回滚。"""

from datetime import date
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from apps.audit.models import OperationLog
from apps.audit.services.operation_log_presentation import (
    build_operation_log_presentation,
    get_operation_log_module_name,
)
from apps.integrations.models import IntegrationConnection
from apps.integrations.warehouse.error import BundleQueryError
from apps.inventory.models import BundleMapping, BundleMappingItem
from apps.inventory.services.bundle_service import save_bundles
from apps.inventory.services.bundle_sync_service import (
    BundleSyncConflictError,
    _get_last_sync_date,
    _get_sync_range,
    sync_bundles,
)
from apps.users.models import User


class BundleServiceTests(TestCase):
    def setUp(self):
        self.connection = IntegrationConnection.objects.create(
            name="元仓测试连接", provider_code="yc", credential_ciphertext="test",
        )
        self.row = {
            "bundle_id": "001",
            "bundle_sku": "SET-A",
            "bundle_name": "测试组合",
            "items": [{"product_sku": "SKU-A", "required_quantity": 2}],
        }

    def test_last_sync_date_uses_latest_success_for_current_connection(self):
        connection_id = self.connection.pk
        self.assertIsNone(_get_last_sync_date(connection_id))

        # 即使没有采集到组合，也应记录完整采集的结束日期。
        start, end = date(2026, 9, 10), date(2026, 9, 15)
        save_bundles(connection_id, [], complete_range=(start, start))
        save_bundles(connection_id, [], complete_range=(start, end))
        save_bundles(connection_id, [])
        failed_log = OperationLog.objects.latest("pk")
        failed_log.result = OperationLog.Result.FAILED
        failed_log.save(update_fields=["result"])
        other = IntegrationConnection.objects.create(name="其他连接", provider_code="yc", credential_ciphertext="test")
        save_bundles(other.pk, [], complete_range=(start, start))
        self.assertEqual(_get_last_sync_date(connection_id), end)

    def test_last_sync_date_returns_none_for_missing_or_invalid_date(self):
        connection_id = self.connection.pk
        save_bundles(connection_id, [])
        self.assertIsNone(_get_last_sync_date(connection_id))
        log = OperationLog.objects.latest("pk")
        for value in (None, 123, "2026-02-30"):
            with self.subTest(value=value):
                OperationLog.objects.filter(pk=log.pk).update(changes={"end_date": value})
                self.assertIsNone(_get_last_sync_date(connection_id))

    def test_sync_range_uses_last_success_and_keeps_full_start_limit(self):
        start, end = date(2026, 9, 10), date(2026, 12, 15)
        cases = [
            (None, start),
            (date(2026, 9, 9), start),
            (date(2026, 9, 12), start),
            (date(2026, 12, 16), start),
            (date(2026, 12, 15), date(2026, 12, 8)),
            (date(2026, 12, 1), date(2026, 11, 24)),
        ]
        for last_date, expected_start in cases:
            with self.subTest(last_date=last_date):
                with patch("apps.inventory.services.bundle_sync_service._get_last_sync_date", return_value=last_date):
                    result = _get_sync_range(self.connection.pk, start_date=start, end_date=end)
                self.assertEqual(result, (expected_start, end))

    def test_sync_range_rejects_reversed_dates(self):
        with self.assertRaises(ValueError):
            _get_sync_range(self.connection.pk, start_date=date(2026, 12, 15), end_date=date(2026, 12, 14))

    def test_success_records_counts_and_display_summary(self):
        operator = User.objects.create(username="bundleoperator", status=User.Status.ACTIVE)
        counts = save_bundles(
            self.connection.pk,
            [self.row],
            operator=operator,
            audit_context={"request_method": "POST", "request_path": "/test/"},
        )
        self.assertEqual(counts, {"created_count": 1, "updated_count": 0, "unchanged_count": 0})
        log = OperationLog.objects.get(action="inventory.sync_bundles")
        self.assertEqual(log.operator_id, operator.pk)
        self.assertEqual(log.target_id, str(self.connection.pk))
        self.assertEqual(log.summary, "同步了连接【元仓测试连接】的组合关系")
        self.assertEqual(log.request_method, "POST")
        self.assertEqual(log.request_path, "/test/")
        self.assertEqual(log.changes, counts)
        self.assertEqual(get_operation_log_module_name(log), "库存")
        self.assertEqual(build_operation_log_presentation(log)["changes"], [
            {"field": "created_count", "label": "新增数量", "value": 1},
            {"field": "updated_count", "label": "更新数量", "value": 0},
            {"field": "unchanged_count", "label": "未变化数量", "value": 0},
        ])

    def test_batch_create_matches_children_by_connection_and_external_id(self):
        """跨批次新增时，同一来源 ID 在不同连接下的子商品互不影响。"""
        other = IntegrationConnection.objects.create(
            name="另一条连接", provider_code="yc", credential_ciphertext="test",
        )
        save_bundles(other.pk, [self.row])
        rows = [
            {
                "bundle_id": key,
                "bundle_sku": f"SET-{key}",
                "items": [{"product_sku": f"SKU-{key}", "required_quantity": 2}],
            }
            for key in ("003", "001", "002")
        ]
        with patch("apps.inventory.services.bundle_service.BUNDLE_BATCH_SIZE", 2):
            with CaptureQueriesContext(connection) as queries:
                counts = save_bundles(self.connection.pk, rows)

        self.assertEqual(counts["created_count"], 3)
        inserts = [
            query for query in queries
            if query["sql"].startswith("INSERT") and "inventory_bundle_mapping" in query["sql"]
        ]
        self.assertEqual(len(inserts), 4)
        items = BundleMappingItem.objects.filter(bundle__connection=self.connection)
        self.assertCountEqual(
            items.values_list("bundle__external_id", "product_sku"),
            [("003", "SKU-003"), ("001", "SKU-001"), ("002", "SKU-002")],
        )
        self.assertEqual(save_bundles(self.connection.pk, rows)["unchanged_count"], 3)

    def test_batch_update_only_writes_changed_bundles_and_items(self):
        """跨批次更新主表和子商品，验证清空、保留及重复同步的统计。"""
        rows = [{**self.row, "bundle_id": str(i)} for i in range(6)]
        save_bundles(self.connection.pk, rows)
        items = BundleMappingItem.objects.filter(bundle__connection=self.connection)
        original_ids = dict(items.values_list("bundle__external_id", "pk"))
        for i in range(3):
            rows[i]["bundle_name"] = f"组合{i}"
            rows[i]["status"] = i
        rows[0]["items"] = [{"product_sku": "B", "required_quantity": 3}]
        rows[1]["items"] = [{"product_sku": "C", "required_quantity": 4}]
        rows[3]["items"] = []
        rows[4]["bundle_sku"] = "SET-NEW"

        with patch("apps.inventory.services.bundle_service.BUNDLE_BATCH_SIZE", 2):
            with CaptureQueriesContext(connection) as queries:
                counts = save_bundles(self.connection.pk, rows)

        self.assertEqual(counts, {"created_count": 0, "updated_count": 5, "unchanged_count": 1})
        writes = [
            query["sql"].split()[0] for query in queries
            if "inventory_bundle_mapping" in query["sql"]
        ]
        # 三次资料更新，六条记录按每批两条另外更新时间。
        self.assertEqual(writes.count("UPDATE"), 6)
        time_updates = [
            query for query in queries
            if query["sql"].startswith("UPDATE") and "last_synced_at" in query["sql"]
        ]
        self.assertEqual(len(time_updates), 3)
        self.assertEqual(writes.count("DELETE"), 2)
        self.assertEqual(writes.count("INSERT"), 1)
        current_ids = dict(items.values_list("bundle__external_id", "pk"))
        self.assertNotIn("3", current_ids)
        for key in ("2", "4", "5"):
            self.assertEqual(current_ids[key], original_ids[key])
        self.assertEqual(save_bundles(self.connection.pk, rows)["unchanged_count"], 6)

    def test_source_id_follows_database_case_matching(self):
        """大小写等价的来源 ID 复用同一组合，同批重复时回滚。"""
        row = {**self.row, "bundle_id": "ABC"}
        save_bundles(self.connection.pk, [row])
        if not BundleMapping.objects.filter(connection=self.connection, external_id="abc").exists():
            self.skipTest("当前数据库区分来源 ID 大小写。")

        changed = {**row, "bundle_id": "abc", "bundle_name": "已修改"}
        counts = save_bundles(self.connection.pk, [self.row, changed])
        self.assertEqual(counts, {"created_count": 1, "updated_count": 1, "unchanged_count": 0})
        with self.assertRaises(ValidationError):
            save_bundles(self.connection.pk, [row, changed])
        self.assertEqual(BundleMapping.objects.get(external_id="ABC").bundle_name, "已修改")

    def test_complete_sync_deactivates_only_missing_in_range_and_restores(self):
        """完整空清单只影响同一连接和采集区间，重新出现时恢复原记录。"""
        day = date(2026, 12, 12)
        row = {**self.row, "create_at": "2026-12-12 23:59:59"}
        rows = [
            row,
            {**self.row, "bundle_id": "002", "create_at": "2026-12-13 00:00:00"},
            {**self.row, "bundle_id": "003"},
            {**self.row, "bundle_id": "004", "create_at": "2026-12-12 00:00:00"},
        ]
        other = IntegrationConnection.objects.create(name="其他连接", provider_code="yc", credential_ciphertext="test")
        save_bundles(other.pk, [row])
        save_bundles(self.connection.pk, rows)
        local = BundleMapping.objects.filter(connection=self.connection)
        bundle = local.get(external_id="001")
        previous = bundle.last_synced_at
        self.assertIsNotNone(previous)
        with patch("apps.inventory.services.bundle_sync_service.get_bundles") as fetch:
            fetch.return_value = self.connection, {"count": 0, "results": []}
            sync_bundles(self.connection.pk, start_date=day, end_date=day)
            self.assertCountEqual(local.filter(is_active=False).values_list("external_id", flat=True), ["001", "004"])
            self.assertTrue(BundleMapping.objects.get(connection=other).is_active)
            bundle.refresh_from_db()
            self.assertEqual(bundle.last_synced_at, previous)
            self.assertEqual(OperationLog.objects.latest("pk").changes["deactivated_count"], 2)

            fetch.return_value = self.connection, {"count": 1, "results": [row]}
            counts = sync_bundles(self.connection.pk, start_date=day, end_date=day)
            self.assertEqual(counts["updated_count"], 1)
            bundle.refresh_from_db()
            self.assertTrue(bundle.is_active)
            self.assertGreater(bundle.last_synced_at, previous)
            self.assertEqual(sync_bundles(self.connection.pk, start_date=day, end_date=day)["unchanged_count"], 1)

    def test_incomplete_or_overlapping_sync_cannot_deactivate_bundles(self):
        day = date(2026, 12, 12)
        row = {**self.row, "create_at": "2026-12-12 12:00:00"}
        save_bundles(self.connection.pk, [row])

        def finish_other_sync(*args, **kwargs):
            save_bundles(self.connection.pk, [row])
            return self.connection, {"count": 0, "results": []}

        with patch("apps.inventory.services.bundle_sync_service.get_bundles") as fetch:
            fetch.return_value = self.connection, {"count": 1, "results": []}
            with self.assertRaises(BundleQueryError):
                sync_bundles(self.connection.pk, start_date=day, end_date=day)
            fetch.side_effect = finish_other_sync
            with self.assertRaises(BundleSyncConflictError):
                sync_bundles(self.connection.pk, start_date=day, end_date=day)
        self.assertTrue(BundleMapping.objects.get(connection=self.connection).is_active)

    def test_log_failure_rolls_back_new_and_existing_bundles(self):
        save_bundles(self.connection.pk, [self.row])
        updated = {
            **self.row,
            "bundle_name": "修改后的组合",
            "items": [{"product_sku": "SKU-B", "required_quantity": 5}],
        }
        new = {**self.row, "bundle_id": "002", "bundle_sku": "SET-B"}

        with patch(
            "apps.inventory.services.bundle_service.create_operation_log",
            side_effect=RuntimeError("测试日志写入失败"),
        ):
            with self.assertRaisesRegex(RuntimeError, "测试日志写入失败"):
                save_bundles(self.connection.pk, [updated, new])

        bundle = BundleMapping.objects.get(connection=self.connection)
        self.assertEqual(bundle.bundle_name, self.row["bundle_name"])
        self.assertEqual(list(BundleMappingItem.objects.values_list("product_sku", "required_quantity")), [
            ("SKU-A", 2),
        ])
        self.assertEqual(OperationLog.objects.filter(action="inventory.sync_bundles").count(), 1)
