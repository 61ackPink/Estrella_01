"""
-*- coding: utf-8 -*-
@File  : test_product_mapping_api.py
@Author: 61ackPink
@Time : 2026/12/15
@Desc : 验证商品关联接口、权限隔离和操作日志
"""

from unittest.mock import patch

from django.urls import reverse
from rest_framework.test import APITestCase

from apps.audit.models import OperationLog
from apps.integrations.models import IntegrationConnection
from apps.integrations.services.credential_crypto import CredentialCryptoError
from apps.integrations.warehouse.error import ProductQueryError
from apps.inventory.models import ProductMapping
from apps.products.models import Product
from apps.rbac.models import Permission, Role
from apps.users.models import User
from apps.users.services import create_access_token
from apps.warehouse.models import Warehouse


class ProductMappingAPITests(APITestCase):
    def setUp(self):
        self.role = Role.objects.create(name="商品关联角色", code="mapping_manager")
        self.permission = Permission.objects.create(code="inventory.product_mapping.manage", name="商品关联管理")
        self.role.permissions.add(self.permission)
        self.user = User.objects.create(username="manager", role=self.role, status=User.Status.ACTIVE)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {create_access_token(self.user)}")

        self.connection = IntegrationConnection.objects.create(
            name="测试连接", provider_code="yc", credential_ciphertext="dummy",
        )
        warehouse = Warehouse.objects.create(connection=self.connection, warehouse_code="055", site_code="TH")
        self.product = Product.objects.create(sku="P001", name_zh="礼袋", status=Product.Status.ACTIVE)
        self.params = {"connection_id": self.connection.pk, "warehouse_id": warehouse.pk, "product_id": self.product.pk}
        self.body = {**self.params, "product_sku": "001A"}
        self.url = reverse("inventory:product-mapping")
        self.options_url = reverse("inventory:product-mapping-options")
        self.scope = {"connection_id": self.connection.pk, "warehouse_id": warehouse.pk}
        products = patch("apps.inventory.services.product_mapping_service.get_products")
        self.fetch = products.start()
        self.addCleanup(products.stop)
        self.fetch.return_value = self.connection, {"results": [{"product_sku": "001A"}]}

    def detail_url(self, mapping_id):
        return reverse("inventory:product-mapping-detail", kwargs={"mapping_id": mapping_id})

    def delete_url(self, mapping_id):
        return reverse("inventory:product-mapping-delete", kwargs={
            "connection_id": self.connection.pk, "mapping_id": mapping_id,
        })

    def test_options_search_and_pagination(self):
        """商品关联权限可独立搜索正常商品，只返回四个公开字段。"""
        other = Product.objects.create(sku="P002", name_zh="礼盒", name_en="Gift Box", status=Product.Status.ACTIVE)
        for state in (Product.Status.DRAFT, Product.Status.DISABLED):
            Product.objects.create(name_zh="礼袋", sku=f"P-{state}", status=state)
        response = self.client.get(self.options_url, self.scope)
        self.assertEqual(response.status_code, 200)
        data = response.json()["data"]
        self.assertEqual(data["page_size"], 20)
        self.assertEqual(data["count"], 2)
        self.assertEqual(data["results"][0], {
            "id": self.product.pk, "sku": "P001", "name_zh": "礼袋", "is_mapped": False,
        })
        for keyword in ("002", " 盒 ", "Gift"):
            data = self.client.get(self.options_url, {**self.scope, "keyword": keyword}).json()["data"]
            self.assertEqual([row["id"] for row in data["results"]], [other.pk])

        params = {**self.scope, "keyword": "礼", "page": 2, "page_size": 1}
        data = self.client.get(self.options_url, params).json()["data"]
        self.assertEqual(data["total_pages"], 2)
        self.assertEqual(data["results"][0]["id"], other.pk)
        self.fetch.assert_not_called()

    def test_options_isolate_connection_and_site(self):
        ProductMapping.objects.create(connection=self.connection, site_code="TH", product_sku="A", product=self.product)
        other = IntegrationConnection.objects.create(name="其他连接", provider_code="yc", credential_ciphertext="test")
        for connection, site, expected in (
            (self.connection, "TH", True), (self.connection, "VN", False), (other, "TH", False),
        ):
            warehouse = Warehouse.objects.create(connection=connection, warehouse_code=site, site_code=site)
            response = self.client.get(self.options_url, {"connection_id": connection.pk, "warehouse_id": warehouse.pk})
            self.assertEqual(response.json()["data"]["results"][0]["is_mapped"], expected)
        self.fetch.assert_not_called()

    def test_options_validate_scope_and_permission(self):
        for extra in ({"page": 0}, {"page_size": 101}, {"keyword": ["A", "B"]}, {"status": "draft"}):
            self.assertEqual(self.client.get(self.options_url, {**self.scope, **extra}).status_code, 400)
        wrong = {**self.scope, "connection_id": self.connection.pk + 1}
        self.assertEqual(self.client.get(self.options_url, wrong).status_code, 404)
        self.connection.is_active = False
        self.connection.save(update_fields=["is_active"])
        response = self.client.get(self.options_url, self.scope)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["errors"]["code"], "connection_inactive")
        self.role.permissions.set([Permission.objects.create(code="inventory.stock.view", name="查看库存")])
        self.assertEqual(self.client.get(self.options_url, self.scope).status_code, 403)
        self.fetch.assert_not_called()

    def test_create_update_delete_and_audit(self):
        response = self.client.post(self.url, self.body, format="json")
        self.assertEqual(response.status_code, 201)
        data = response.json()["data"]
        self.assertEqual(set(data), {
            "id", "connection_id", "site_code", "product_sku", "product_id",
            "internal_sku", "product_name", "created_at", "updated_at",
        })
        self.assertEqual(data["internal_sku"], "P001")
        self.assertEqual(data["site_code"], "TH")
        self.assertEqual(data["product_sku"], "001A")
        log = OperationLog.objects.latest("pk")
        self.assertEqual(log.operator_id, self.user.pk)
        self.assertEqual(log.summary, "为海外仓商品【001A】建立了商品关联")

        new = Product.objects.create(sku="P002", name_zh="礼盒", status=Product.Status.ACTIVE)
        response = self.client.patch(self.detail_url(data["id"]), {**self.params, "product_id": new.pk}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"]["product_name"], "礼盒")
        log = OperationLog.objects.latest("pk")
        self.assertIn("将商品编号【%s】修改为【%s】" % (self.product.pk, new.pk), log.summary)
        self.assertEqual(log.changes["internal_sku"], {"before": "P001", "after": "P002"})

        self.fetch.reset_mock()
        response = self.client.delete(self.delete_url(data["id"]))
        self.assertEqual(response.status_code, 200)
        self.fetch.assert_not_called()
        self.assertFalse(ProductMapping.objects.exists())
        self.assertEqual(Product.objects.count(), 2)
        self.assertEqual(OperationLog.objects.latest("pk").summary, "解除了海外仓商品【001A】的商品关联")

    def test_read_permission_cannot_write(self):
        self.role.permissions.set([Permission.objects.create(code="inventory.stock.view", name="查看库存")])
        self.assertEqual(self.client.post(self.url, self.body, format="json").status_code, 403)
        self.assertEqual(self.client.patch(self.detail_url(1), self.params, format="json").status_code, 403)
        self.assertEqual(self.client.delete(self.delete_url(1)).status_code, 403)
        self.fetch.assert_not_called()
        self.assertEqual(OperationLog.objects.filter(
            action=self.permission.code, failure_code="rbac_permission_denied",
            summary="尝试管理海外仓商品关联",
        ).count(), 3)

    def test_invalid_fields_and_delete_body(self):
        for extra in ({"site_code": "VN"}, {"product_sku": 123}, {"product_id": 0}):
            response = self.client.post(self.url, {**self.body, **extra}, format="json")
            self.assertEqual(response.status_code, 400)
        self.assertEqual(self.client.patch(self.detail_url(1), self.body, format="json").status_code, 400)
        self.assertEqual(self.client.delete(self.delete_url(1), {}, format="json").status_code, 400)
        self.fetch.assert_not_called()

    def test_duplicates_and_missing_records(self):
        self.assertEqual(self.client.post(self.url, self.body, format="json").status_code, 201)
        response = self.client.post(self.url, self.body, format="json")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["errors"]["code"], "product_sku_already_mapped")
        self.assertEqual(OperationLog.objects.latest("pk").summary, "尝试为海外仓商品【001A】建立商品关联")
        missing = ProductMapping.objects.get().pk + 1
        self.assertEqual(self.client.patch(self.detail_url(missing), self.params, format="json").status_code, 404)
        self.assertEqual(self.client.delete(self.delete_url(missing)).status_code, 404)
        self.assertEqual(ProductMapping.objects.count(), 1)

    def test_provider_failures_are_safe(self):
        for error, expected in (
            (ProductQueryError("product_query_timeout"), 504),
            (ProductQueryError("product_total_changed"), 409),
            (ProductQueryError("product_query_failed"), 502),
            (CredentialCryptoError("private-value"), 503),
        ):
            self.fetch.side_effect = error
            response = self.client.post(self.url, self.body, format="json")
            self.assertEqual(response.status_code, expected)
            self.assertNotIn("private-value", str(response.json()))
            log = OperationLog.objects.latest("pk")
            self.assertEqual(log.result, OperationLog.Result.FAILED)
            self.assertNotIn("private-value", log.failure_message)
        self.assertFalse(ProductMapping.objects.exists())
