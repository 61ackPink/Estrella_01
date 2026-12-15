"""
-*- coding: utf-8 -*-
@File  : test_stock_api.py
@Time : 2026/12/9
@Desc : 新版整仓库存接口测试
"""

from unittest.mock import patch

from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from rest_framework.test import APITestCase

from apps.integrations.models import IntegrationConnection
from apps.integrations.warehouse.error import ProductQueryError, StockQueryError
from apps.inventory.models import ProductMapping
from apps.products.models import Product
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
            "mapping_id": None,
            "product_id": None,
            "internal_sku": None,
            "internal_name": None,
            "is_mapped": False,
        })
        self.assertIsNone(data["results"][1]["image_url"])
        self.assertEqual(data["results"][1]["available_quantity"], 0)

    def test_stock_reads_local_mappings_once_even_if_product_query_fails(self):
        self.role.permissions.add(self.permission)
        self.warehouse.site_code = "TH"
        self.warehouse.save(update_fields=["site_code"])
        for sku in ("A", "B"):
            product = Product.objects.create(sku=f"P-{sku}", name_zh=f"内部商品{sku}", status=Product.Status.ACTIVE)
            ProductMapping.objects.create(connection=self.connection, site_code="TH", product_sku=sku, product=product)
        first = ProductMapping.objects.get(product_sku="A")
        ProductMapping.objects.create(connection=self.connection, site_code="VN", product_sku="C", product=first.product)
        rows = [
            {"warehouseCode": "055", "customerSku": sku, "customerSkuName": "外部商品", "available": 1}
            for sku in ("A", "B", " A ", "C")
        ]
        with (
            patch("apps.integrations.warehouse.query.load_connection_access", return_value=(self.connection, {}, "test")),
            patch("apps.integrations.warehouse.yc.stock.STOCK_PAGE_SIZE", 4),
            patch("apps.integrations.warehouse.yc.stock.YcClient.auth_post", return_value={
                "data": {"page": 1, "prePage": 4, "total": 4, "list": rows},
            }) as post,
            patch("apps.inventory.services.stock_service.get_products", side_effect=ProductQueryError("product_query_timeout")) as fetch,
            CaptureQueriesContext(connection) as queries,
        ):
            response = self.client.get(self.url, self.params)

        self.assertEqual(response.status_code, 200)
        post.assert_called_once()
        fetch.assert_called_once_with(self.connection.pk)
        self.assertEqual(sum(ProductMapping._meta.db_table in q["sql"] for q in queries), 1)
        self.assertEqual(sum(Product._meta.db_table in q["sql"] for q in queries), 1)
        results = response.json()["data"]["results"]
        self.assertEqual([row["is_mapped"] for row in results], [True, True, True, False])
        self.assertEqual([row["internal_sku"] for row in results], ["P-A", "P-B", "P-A", None])
        self.assertEqual(results[0]["mapping_id"], first.pk)
        self.assertEqual(results[0]["product_id"], first.product_id)
        self.assertEqual(results[0]["internal_name"], "内部商品A")
        self.assertEqual(results[0]["product_name"], "外部商品")
        self.assertEqual(results[2]["product_sku"], " A ")
        self.assertIsNone(results[3]["mapping_id"])
        self.assertNotIn("purchase_cost", results[0])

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
