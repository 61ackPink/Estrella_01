"""
-*- coding: utf-8 -*-
@File  : test_stock_api.py
@Time : 2026/12/9
@Desc : 新版整仓库存接口测试
"""

from unittest.mock import patch

from django.urls import reverse
from rest_framework.test import APITestCase

from apps.integrations.models import IntegrationConnection
from apps.integrations.warehouse.error import StockQueryError
from apps.rbac.models import Permission, Role
from apps.users.models import User
from apps.users.services import create_access_token
from apps.warehouse.models import Warehouse


class StockAPITests(APITestCase):
    def setUp(self):
        self.role = Role.objects.create(name="库存查询角色", code="inventory_reader")
        self.permission = Permission.objects.create(code="inventory.stock.view", name="查看库存")
        user = User.objects.create(
            username="inventoryreader", nickname="测试用户", role=self.role, status=User.Status.ACTIVE,
        )
        self.connection = IntegrationConnection.objects.create(
            name="库存测试连接", provider_code="yc", credential_ciphertext="dummy",
        )
        self.warehouse = Warehouse.objects.create(connection=self.connection, warehouse_code="055")
        self.params = {"connection_id": self.connection.pk, "warehouse_id": self.warehouse.pk}
        self.url = reverse("inventory:stock")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {create_access_token(user)}")

    def test_returns_all_stock_for_local_warehouse_id(self):
        self.role.permissions.add(self.permission)
        rows = [
            {"warehouseCode": "055", "customerSku": "A", "customerSkuName": "商品 A", "available": 1},
            {"warehouseCode": "055", "customerSku": "B", "customerSkuName": "商品 B", "available": 0},
        ]
        pages = [
            {"data": {"page": page, "prePage": 1, "total": 2, "list": [row]}}
            for page, row in enumerate(rows, start=1)
        ]

        with (
            patch("apps.integrations.warehouse.query.load_connection_access", return_value=(self.connection, {}, "test")),
            patch("apps.integrations.warehouse.yc.stock.STOCK_PAGE_SIZE", 1),
            patch("apps.integrations.warehouse.yc.stock.YcClient.auth_post", side_effect=pages) as post,
            patch("apps.inventory.services.stock_service.get_products", return_value=(
                self.connection, {"results": [{"product_sku": "A", "image_url": "https://example.com/a.jpg"}]},
            )),
        ):
            response = self.client.get(self.url, self.params)

        self.assertEqual(response.status_code, 200)
        self.assertEqual([call.kwargs["payload"] for call in post.call_args_list], [
            {"warehouseCode": "055", "page": 1, "prePage": 1},
            {"warehouseCode": "055", "page": 2, "prePage": 1},
        ])
        data = response.json()["data"]
        self.assertEqual(data["warehouse"]["id"], self.warehouse.pk)
        self.assertEqual(data["count"], len(data["results"]))
        self.assertEqual(data["results"][0], {
            "product_sku": "A",
            "erp_sku": None,
            "product_name": "商品 A",
            "product_name_en": None,
            "available_quantity": 1,
            "prepare_quantity": None,
            "pending_quantity": None,
            "occupied_quantity": None,
            "image_url": "https://example.com/a.jpg",
        })
        self.assertIsNone(data["results"][1]["image_url"])
        self.assertEqual(data["results"][1]["available_quantity"], 0)

    def test_permission_and_parameter_checks_stop_before_stock_query(self):
        with patch("apps.inventory.services.stock_service.get_stock") as read:
            self.assertEqual(self.client.get(self.url, self.params).status_code, 403)
            self.role.permissions.add(self.permission)
            old_params = {"connection_id": self.connection.pk, "warehouse_code": "055", "page": 1}
            self.assertEqual(self.client.get(self.url, old_params).status_code, 400)
            invalid_params = {**self.params, "warehouse_id": 0}
            self.assertEqual(self.client.get(self.url, invalid_params).status_code, 400)
            read.assert_not_called()

    def test_rejects_warehouse_under_another_connection_and_disabled_warehouse(self):
        self.role.permissions.add(self.permission)
        other = IntegrationConnection.objects.create(name="其他连接", provider_code="yc", credential_ciphertext="dummy")

        with patch("apps.inventory.services.stock_service.get_stock") as read:
            self.assertEqual(self.client.get(self.url, {**self.params, "connection_id": other.pk}).status_code, 404)
            Warehouse.objects.filter(pk=self.warehouse.pk).update(is_enabled=False)
            self.assertEqual(self.client.get(self.url, self.params).status_code, 400)
            read.assert_not_called()

    def test_translates_provider_failures(self):
        self.role.permissions.add(self.permission)

        for code, http_status in (("stock_query_timeout", 504), ("stock_total_changed", 409), ("stock_query_failed", 502)):
            with self.subTest(code=code):
                with patch("apps.inventory.services.stock_service.get_stock", side_effect=StockQueryError(code)):
                    response = self.client.get(self.url, self.params)
                self.assertEqual(response.status_code, http_status)
                self.assertEqual(response.json()["errors"]["code"], code)
