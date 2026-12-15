"""验证组合入库的操作日志和事务回滚。"""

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
from apps.inventory.models import BundleMapping, BundleMappingItem
from apps.inventory.services.bundle_service import save_bundles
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
        # 三条名称和状态变化分两批，另一个 SKU 单独更新。
        self.assertEqual(writes.count("UPDATE"), 3)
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
