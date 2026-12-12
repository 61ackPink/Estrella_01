"""验证组合入库的操作日志和事务回滚。"""

from unittest.mock import patch

from django.test import TestCase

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
