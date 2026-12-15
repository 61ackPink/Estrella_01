"""
-*- coding: utf-8 -*-
@File  : test_bundle_api.py
@Author: 61ackPink
@Time : 2026/12/15
@Desc : 组合库存查询和组合同步接口自动化测试
"""

from datetime import date, datetime
from unittest.mock import patch

from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.audit.models import OperationLog
from apps.integrations.models import IntegrationConnection
from apps.inventory.models import BundleMapping, BundleMappingItem
from apps.rbac.models import Permission, Role
from apps.users.models import User
from apps.users.services import create_access_token
from apps.warehouse.models import Warehouse


class BundleAPITests(APITestCase):
    """组合库存接口测试。"""

    def setUp(self):
        """准备每次测试需要的基础数据。"""

        # 1. 创建测试角色，并授予查看组合的权限。
        self.role = Role.objects.create(
            name="组合查询角色",
            code="bundle_reader",
        )
        self.permission = Permission.objects.create(
            code="inventory.bundles.view",
            name="查看组合",
        )
        self.role.permissions.add(self.permission)

        # 2. 创建测试用户，生成 Token 并模拟登录。
        user = User.objects.create(
            username="bundlereader",
            nickname="测试用户",
            role=self.role,
            status=User.Status.ACTIVE,
        )
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {create_access_token(user)}"
        )

        # 3. 创建第三方连接和仓库。
        self.connection = IntegrationConnection.objects.create(
            name="元仓测试连接",
            provider_code="yc",
            credential_ciphertext="dummy",
        )
        self.warehouse = Warehouse.objects.create(
            connection=self.connection,
            warehouse_code="055",
        )

        # 4. 创建组合商品。
        self.bundle = BundleMapping.objects.create(
            connection=self.connection,
            external_id="001",
            bundle_sku="SET-001",
            bundle_name="测试组合",
        )

        # 5. 批量创建组合下的两个子商品。
        BundleMappingItem.objects.bulk_create([
            BundleMappingItem(
                bundle=self.bundle,
                product_sku="A",
                product_name="商品A",
                required_quantity=2,
            ),
            BundleMappingItem(
                bundle=self.bundle,
                product_sku="B",
                product_name="商品B",
                required_quantity=3,
            ),
        ])

        # 6. 准备组合库存查询地址和请求参数。
        self.url = reverse("inventory:bundle-stock")
        self.params = {
            "connection_id": self.connection.pk,
            "warehouse_id": self.warehouse.pk,
        }

    def test_sync_uses_actual_range_for_query_status_and_log(self):
        """首次全量、日常增量、手动全量，范围外的历史组合保持有效。"""
        self.role.permissions.add(Permission.objects.create(code="inventory.bundles.sync", name="同步组合"))
        url = reverse("inventory:bundle-sync", kwargs={"connection_id": self.connection.pk})
        today = date(2026, 12, 15)
        start = date(2026, 9, 10)
        with (
            patch("apps.inventory.api.views.bundle_sync.timezone.localdate", return_value=today),
            patch("apps.inventory.services.bundle_sync_service.get_bundles") as fetch,
        ):
            fetch.return_value = self.connection, {"count": 0, "results": []}
            for query, mode, expected_start in [
                ("", "full", start),
                ("", "incremental", date(2026, 12, 8)),
                ("?sync_mode=incremental", "incremental", date(2026, 12, 8)),
                ("?sync_mode=full", "full", start),
            ]:
                with self.subTest(query=query, mode=mode):
                    response = self.client.post(url + query)
                    self.assertEqual(response.status_code, 200)
                    fetch.assert_called_with(self.connection.pk, start_date=expected_start, end_date=today)
                    log = OperationLog.objects.filter(action="inventory.sync_bundles").latest("pk")
                    self.assertEqual(log.changes["sync_mode"], mode)
                    self.assertEqual(log.changes["start_date"], expected_start.isoformat())
                    self.assertEqual(log.changes["end_date"], today.isoformat())
                    if query == "" and mode == "full":
                        # 首次同步后模拟一条创建于回溯范围之前的历史组合。
                        self.bundle.source_created_at = timezone.make_aware(datetime(2026, 10, 15))
                        self.bundle.save(update_fields=["source_created_at"])
                    else:
                        self.bundle.refresh_from_db()
                        self.assertEqual(self.bundle.is_active, mode == "incremental")

    def test_sync_rejects_invalid_mode_before_collection(self):
        self.role.permissions.add(Permission.objects.create(code="inventory.bundles.sync", name="同步组合"))
        url = reverse("inventory:bundle-sync", kwargs={"connection_id": self.connection.pk})
        with patch("apps.inventory.services.bundle_sync_service.get_bundles") as fetch:
            for query in ("?sync_mode=", "?sync_mode=other", "?sync_mode=full&sync_mode=incremental"):
                with self.subTest(query=query):
                    self.assertEqual(self.client.post(url + query).status_code, 400)
                    self.assertEqual(OperationLog.objects.latest("pk").failure_code, "bundle_sync_invalid_mode")
            fetch.assert_not_called()

    def test_bundle_available_sets(self):
        """验证组合商品的可组套数计算。"""
        BundleMapping.objects.create(
            connection=self.connection, external_id="002", bundle_sku="SET-002", is_active=False,
        )

        # 1. 模拟整仓库存查询返回的数据。
        stock = {
            "connection_id": self.connection.pk,
            "warehouse": {
                "id": self.warehouse.pk,
                "warehouse_code": "055",
            },
            "count": 2,
            "fetched_at": timezone.now(),
            "results": [
                {"product_sku": "A", "available_quantity": 10},
                {"product_sku": "B", "available_quantity": 8},
            ],
        }

        # 2. 替换实际库存查询函数，使用模拟数据。
        with patch(
                "apps.inventory.services.bundle_stock_service.get_warehouse_stock",
                return_value=stock,
        ) as mock_stock:
            # 3. 请求组合库存查询接口。
            response = self.client.get(self.url, self.params)
            mock_stock.assert_called_once_with(**self.params, include_mappings=False)

            # 4. 验证接口请求成功。
            self.assertEqual(response.status_code, 200)

            data = response.json()["data"]
            self.assertEqual(data["count"], 1)

            # 5. 验证组合商品及其子商品。
            bundle = data["results"][0]
            self.assertEqual(bundle["bundle_sku"], "SET-001")
            self.assertEqual(len(bundle["items"]), 2)

            # 6. 验证可组套数。
            # 商品 A：10 // 2 = 5 套。
            # 商品 B：8 // 3 = 2 套。
            # 最终可组套数为 2 套。
            self.assertEqual(bundle["available_sets"], 2)

            # 7. 模拟商品 B 缺货。
            stock["results"][1]["available_quantity"] = 0

            # 8. 重新请求接口，验证可组套数为 0。
            response = self.client.get(self.url, self.params)
            self.assertEqual(response.status_code, 200)

            bundle = response.json()["data"]["results"][0]
            self.assertEqual(bundle["available_sets"], 0)

            # 9. 验证两次查询分别读取了一次整仓库存。
            self.assertEqual(mock_stock.call_count, 2)

    def test_bundle_permissions(self):
        """验证组合查询和同步权限相互独立。"""

        # 1. 准备同步组合接口地址。
        sync_url = reverse(
            "inventory:bundle-sync",
            kwargs={"connection_id": self.connection.pk},
        )

        # 2. 模拟整仓库存数据。
        stock = {
            "connection_id": self.connection.pk,
            "warehouse": {
                "id": self.warehouse.pk,
                "warehouse_code": "055",
            },
            "count": 0,
            "fetched_at": timezone.now(),
            "results": [],
        }

        # 3. 模拟库存查询和组合采集服务。
        with (
            patch(
                "apps.inventory.services.bundle_stock_service.get_warehouse_stock",
                return_value=stock,
            ) as mock_stock,
            patch(
                "apps.inventory.services.bundle_sync_service.get_bundles",
            ) as mock_bundles,
        ):
            # 4. 拥有查看组合权限，允许查询。
            response = self.client.get(self.url, self.params)
            self.assertEqual(response.status_code, 200)
            mock_stock.assert_called_once()

            # 5. 没有同步组合权限，拒绝同步。
            response = self.client.post(sync_url)
            self.assertEqual(response.status_code, 403)

            # 6. 验证权限被拒绝后，没有执行组合采集。
            mock_bundles.assert_not_called()

            # 7. 移除查看组合权限。
            self.role.permissions.remove(self.permission)

            # 8. 再次查询组合，验证访问被拒绝。
            response = self.client.get(self.url, self.params)
            self.assertEqual(response.status_code, 403)

            # 9. 验证库存查询仍然只调用过一次。
            mock_stock.assert_called_once()
