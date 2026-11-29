"""
-*- coding: utf-8 -*-
@File  : test_erp_connections.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 检查连接配置权限、元仓请求和失败提示
"""

import json
import os
import time
from decimal import Decimal
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError, URLError

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase
from rest_framework.test import APITestCase

from apps.audit.models import OperationLog
from apps.overseas_warehouse.providers.contracts.errors import ERPConnectionError
from apps.overseas_warehouse.providers.contracts.warehouse import WarehouseRecord
from apps.overseas_warehouse.providers.yc import YuanCangAdapter
from apps.overseas_warehouse.providers.yc.api.client import _LOGIN_CACHE
from apps.overseas_warehouse.providers.yc.api.endpoints import (
    LOGIN_PATH,
    PRODUCT_DETAIL_PATH,
    PRODUCT_LIST_PATH,
    STOCK_PATH,
    WAREHOUSE_PATH,
)
from apps.overseas_warehouse.providers.yc.config import PRODUCT_IMAGE_CACHE_SECONDS, warehouse_query_enabled
from apps.overseas_warehouse.providers.yc.services.products import _IMAGE_CACHE
from apps.overseas_warehouse.models import InventoryConnection, InventoryProvider
from apps.rbac.models import Permission, Role


YUANCANG_SETTINGS = {
    "YUANCANG_THAILAND_API_BASE_URL": "https://example.invalid",
    "YUANCANG_THAILAND_APP_KEY": "fake-key",
    "YUANCANG_THAILAND_APP_SECRET": "fake-secret",
}
LOGIN_RESPONSE = {"state": "000001", "data": {"tokenType": "Bearer", "token": "fake-token"}}


class YuanCangAdapterTests(SimpleTestCase):
    def setUp(self):
        _LOGIN_CACHE.clear()
        self.addCleanup(_LOGIN_CACHE.clear)
        _IMAGE_CACHE.clear()
        self.addCleanup(_IMAGE_CACHE.clear)
        self.env = patch.dict(os.environ, YUANCANG_SETTINGS)
        self.env.start()
        self.addCleanup(self.env.stop)
        self.adapter = YuanCangAdapter("thailand")

    def respond(self, *results, keep_login=False):
        if not keep_login:
            _LOGIN_CACHE.clear()
        responses = []
        for result in results:
            if isinstance(result, Exception):
                responses.append(result)
                continue
            response = MagicMock()
            response.__enter__.return_value.read.return_value = json.dumps(result).encode()
            responses.append(response)
        self.adapter.client.opener.open = MagicMock(side_effect=responses)
        return self.adapter.client.opener.open

    def test_connection_logs_in_then_queries_warehouses(self):
        send = self.respond(LOGIN_RESPONSE, {"state": "000001", "data": [{"code": "WH-1"}]})
        self.assertEqual(self.adapter.check_connection(), 1)
        login, warehouse = [call.args[0] for call in send.call_args_list]
        self.assertEqual(login.full_url, f"https://example.invalid{LOGIN_PATH}")
        self.assertEqual(json.loads(login.data), {"appKey": "fake-key", "appSecret": "fake-secret"})
        self.assertEqual(warehouse.full_url, f"https://example.invalid{WAREHOUSE_PATH}")
        self.assertEqual(json.loads(warehouse.data), {})
        self.assertEqual(warehouse.get_header("Authorization"), "Bearer fake-token")

    def test_empty_warehouse_list_is_successful(self):
        self.respond(LOGIN_RESPONSE, {"state": "000001", "data": []})
        self.assertEqual(self.adapter.check_connection(), 0)

    def test_login_is_reused_by_new_adapters_for_the_same_account_and_separated_on_config_change(self):
        self.respond(LOGIN_RESPONSE, {"state": "000001", "data": []})
        self.adapter.list_warehouses()
        same_account = YuanCangAdapter("thailand")
        send = self.respond({"state": "000001", "data": {"customerSku": "A"}}, keep_login=True)
        same_account.client.opener.open = send
        self.assertEqual(same_account.get_product_detail(external_sku="A").external_sku, "A")
        self.assertEqual(send.call_count, 1)
        self.assertEqual(send.call_args.args[0].get_header("Authorization"), "Bearer fake-token")

        with patch.dict(os.environ, {"YUANCANG_THAILAND_APP_SECRET": "changed-secret"}):
            changed_account = YuanCangAdapter("thailand")
        send = self.respond(
            {"state": "000001", "data": {"tokenType": "Bearer", "token": "other-token"}},
            {"state": "000001", "data": {"customerSku": "A"}},
            keep_login=True,
        )
        changed_account.client.opener.open = send
        changed_account.get_product_detail(external_sku="A")
        self.assertEqual(send.call_count, 2)
        self.assertEqual(send.call_args.args[0].get_header("Authorization"), "Bearer other-token")

    def test_product_detail_retries_http_401_but_does_not_retry_403(self):
        url = f"https://example.invalid{PRODUCT_DETAIL_PATH}"
        send = self.respond(
            LOGIN_RESPONSE, HTTPError(url, 401, "", {}, None),
            {"state": "000001", "data": {"tokenType": "Bearer", "token": "new-token"}},
            HTTPError(url, 403, "", {}, None),
        )
        with self.assertRaises(ERPConnectionError) as error:
            self.adapter.get_product_detail(external_sku="A")
        self.assertEqual(error.exception.code, "erp_product_access_denied")
        self.assertEqual(send.call_count, 4)
        self.assertEqual(send.call_args.args[0].get_header("Authorization"), "Bearer new-token")

    def test_warehouse_list_normalizes_open_warehouses_and_keeps_leading_zeroes(self):
        send = self.respond(LOGIN_RESPONSE, {"state": "000001", "data": [
            {"code": "055", "siteCode": "TH", "name": "泰国测试仓", "contacts": "不进入清单"},
            {"code": "006", "siteCode": "MY"},
        ]})
        self.assertEqual(self.adapter.list_warehouses(), (
            WarehouseRecord(warehouse_code="055", site_code="TH", name="泰国测试仓"),
            WarehouseRecord(warehouse_code="006", site_code="MY", name=""),
        ))
        self.assertEqual(send.call_args.args[0].full_url, f"https://example.invalid{WAREHOUSE_PATH}")
        self.respond(LOGIN_RESPONSE, {"state": "000001", "data": []})
        self.assertEqual(self.adapter.list_warehouses(), ())

    def test_incomplete_or_duplicate_warehouse_list_never_returns_partial_results(self):
        first = {"code": "WH-1", "siteCode": "TH"}
        for invalid in (
            {"code": "WH-2"},
            {"code": 55, "siteCode": "MY"},
            {"code": "WH-2", "siteCode": ""},
            {"code": "wh-1", "siteCode": "PH"},
        ):
            with self.subTest(invalid=invalid):
                self.respond(LOGIN_RESPONSE, {"state": "000001", "data": [first, invalid]})
                with self.assertRaises(ERPConnectionError) as error:
                    self.adapter.list_warehouses()
                self.assertEqual(error.exception.code, "erp_invalid_response")

    def test_error_message_does_not_repeat_vendor_text(self):
        self.respond({"state": "000401", "msg": "fake-secret"})
        with self.assertRaises(ERPConnectionError) as result:
            self.adapter.check_connection()
        self.assertEqual(result.exception.code, "erp_authentication_failed")
        self.assertNotIn("fake-secret", str(result.exception))

    def test_warehouse_failure_and_bad_response_are_distinct(self):
        for payload, code in [
            ({"state": "000403"}, "erp_warehouse_access_denied"),
            ({"state": "000001", "data": {}}, "erp_invalid_response"),
        ]:
            with self.subTest(code=code):
                self.respond(LOGIN_RESPONSE, payload)
                with self.assertRaises(ERPConnectionError) as result:
                    self.adapter.check_connection()
                self.assertEqual(result.exception.code, code)

    def test_missing_settings_and_timeout(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(ERPConnectionError) as result:
                YuanCangAdapter("thailand")
            self.assertEqual(result.exception.code, "erp_configuration_missing")
        self.adapter.client.opener.open = MagicMock(side_effect=URLError(TimeoutError()))
        with self.assertRaises(ERPConnectionError) as result:
            self.adapter.check_connection()
        self.assertEqual(result.exception.status_code, 504)

    def test_live_stock_uses_warehouse_sku_and_page_and_preserves_each_row(self):
        send = self.respond(LOGIN_RESPONSE, {
            "state": "000001",
            "data": {"list": [
                {
                    "warehouseCode": "WH-1", "siteCode": "TH", "customerSku": "SKU-1",
                    "inventory": 0, "available": "1.25", "prepare": 2, "transfer": 3,
                },
                {"warehouseCode": "WH-1", "customerSku": "SKU-1", "waitShelf": 4.5},
            ], "total": 27, "page": 2, "prePage": 25},
        })
        first, second = self.adapter.get_stock(
            warehouse_code="WH-1", external_sku="SKU-1", page=2, page_size=25, include_images=False,
        ).items
        request = send.call_args.args[0]
        self.assertEqual(request.full_url, f"https://example.invalid{STOCK_PATH}")
        self.assertEqual(request.get_header("Authorization"), "Bearer fake-token")
        self.assertEqual(json.loads(request.data), {
            "warehouseCode": "WH-1", "customerSku": ["SKU-1"], "page": 2, "prePage": 25,
        })
        self.assertEqual((first.warehouse_code, first.site_code, first.external_sku), ("WH-1", "TH", "SKU-1"))
        self.assertEqual(first.total, Decimal("0"))
        self.assertIsNone(first.waiting_for_shelf)
        self.assertEqual(first.available, Decimal("1.25"))
        self.assertEqual((first.preparing, first.transferring), (Decimal("2"), Decimal("3")))
        self.assertEqual(second.waiting_for_shelf, Decimal("4.5"))
        self.assertIsNone(second.total)

    def test_live_stock_page_can_be_empty(self):
        send = self.respond(LOGIN_RESPONSE, {"state": "000001", "data": {
            "list": [], "total": 0, "page": 1, "prePage": 20,
        }})
        self.assertEqual(self.adapter.get_stock(warehouse_code="WH-1", external_sku="SKU-1").items, ())
        self.assertEqual(send.call_count, 2)

    def test_live_queries_normalize_filtered_stock_and_product_fields(self):
        send = self.respond(LOGIN_RESPONSE, {"state": "000001", "data": {
            "list": [{
                "warehouseCode": "055", "customerSku": "A", "customerSkuName": "名称", "available": 0,
            }],
            "total": 1, "page": 1, "prePage": 10,
        }}, {"state": "000001", "data": {"list": [
            {"customerSku": "A", "productImages": [
                "https://example.invalid/stock.jpg?token=secret", "https://example.invalid/stock.jpg",
            ]},
            {"customerSku": "a", "productImages": ["https://example.invalid/wrong.jpg"]},
        ]}})
        stock = self.adapter.get_stock(warehouse_code="055", external_sku="A", page_size=10)
        self.assertEqual(stock.count, 1)
        self.assertEqual(stock.items[0].product_name, "名称")
        self.assertEqual(stock.items[0].image_url, "https://example.invalid/stock.jpg")
        self.assertEqual(json.loads(send.call_args_list[1].args[0].data)["customerSku"], ["A"])
        self.assertTrue(send.call_args.args[0].full_url.endswith(PRODUCT_LIST_PATH))
        self.assertEqual(json.loads(send.call_args.args[0].data)["customerSku"], "A")
        send = self.respond(LOGIN_RESPONSE, {"state": "000001", "data": {
            "customerSku": "A", "productCnName": "名称", "productImages": [
                "https://example.invalid/image.jpg", "https://example.invalid/image.jpg?token=secret",
            ],
            "productSpecs": {"weigh": "1.2"},
        }})
        detail = self.adapter.get_product_detail(external_sku="A")
        self.assertEqual(send.call_args.args[0].full_url, f"https://example.invalid{PRODUCT_DETAIL_PATH}")
        self.assertEqual(detail.images, ("https://example.invalid/image.jpg",))
        self.assertEqual(detail.specifications.weight, "1.2")

    def test_live_stock_reads_one_catalog_page_and_keeps_inventory_if_images_fail(self):
        stock = {"state": "000001", "data": {"list": [
            {"warehouseCode": "055", "customerSku": "A"},
            {"warehouseCode": "055", "customerSku": "B", "available": 6},
            {"warehouseCode": "055", "customerSku": "C", "productImages": ["https://example.invalid/c.jpg"]},
        ], "total": 3, "page": 1, "prePage": 20}}
        for catalog, expected in (
            ({"state": "000429"}, None),
            ({"state": "000001", "data": {"list": [
                {"customerSku": "A", "productImages": ["https://example.invalid/a.jpg"]},
                {"customerSku": "b", "productImages": ["https://example.invalid/wrong.jpg"]},
            ]}}, "https://example.invalid/a.jpg"),
        ):
            with self.subTest(catalog_state=catalog["state"]):
                send = self.respond(LOGIN_RESPONSE, stock, catalog)
                with patch(
                    "apps.overseas_warehouse.providers.yc.services.stock.warehouse_query_enabled", return_value=True,
                ):
                    page = self.adapter.get_stock(warehouse_code="055")
                self.assertEqual(send.call_count, 3)
                self.assertEqual(json.loads(send.call_args.args[0].data), {"page": 1, "prePage": 100})
                self.assertEqual([row.image_url for row in page.items], [expected, None, "https://example.invalid/c.jpg"])
                self.assertEqual(page.items[1].available, Decimal("6"))

    @patch.dict(os.environ, {"YUANCANG_ENABLE_WAREHOUSE_QUERY": "true"})
    def test_live_stock_reuses_images_across_pages_without_reusing_stock(self):
        def stock_page(skus, page, quantity):
            return {"state": "000001", "data": {"list": [
                {"warehouseCode": "055", "customerSku": sku, "available": quantity} for sku in skus
            ], "total": 4, "page": page, "prePage": 2}}

        def catalog(images):
            return {"state": "000001", "data": {"list": [
                {"customerSku": sku, "productImages": [url]} for sku, url in images.items()
            ]}}

        first_images = {sku: f"https://example.invalid/{sku}.jpg" for sku in ("A", "B", "C", "D")}
        first_page = stock_page(("A", "B"), 1, 10)
        second_page = stock_page(("C", "D"), 2, 4)
        self.respond(LOGIN_RESPONSE, first_page, catalog(first_images))
        self.adapter.get_stock(warehouse_code="055", page_size=2)

        same_account = YuanCangAdapter("thailand")
        send = self.respond(second_page, keep_login=True)
        same_account.client.opener.open = send
        result = same_account.get_stock(warehouse_code="055", page=2, page_size=2)
        self.assertEqual([row.image_url for row in result.items], [first_images["C"], first_images["D"]])
        self.assertEqual([row.available for row in result.items], [Decimal("4"), Decimal("4")])
        self.assertEqual(send.call_count, 1)
        self.assertTrue(send.call_args.args[0].full_url.endswith(STOCK_PATH))

        with patch.dict(os.environ, {"YUANCANG_THAILAND_APP_SECRET": "different-credential"}):
            other_account = YuanCangAdapter("thailand")
        other_url = "https://example.invalid/other-c.jpg"
        send = self.respond(LOGIN_RESPONSE, second_page, catalog({"C": other_url}), keep_login=True)
        other_account.client.opener.open = send
        other = other_account.get_stock(warehouse_code="055", page=2, page_size=2)
        self.assertEqual([row.image_url for row in other.items], [other_url, None])

        new_url = "https://example.invalid/new-c.jpg"
        send = self.respond(second_page, catalog({"C": new_url}), keep_login=True)
        same_account.client.opener.open = send
        expired_at = time.time() + PRODUCT_IMAGE_CACHE_SECONDS + 1
        with patch("django.core.cache.backends.locmem.time.time", return_value=expired_at):
            updated = same_account.get_stock(warehouse_code="055", page=2, page_size=2)
        self.assertEqual([row.image_url for row in updated.items], [new_url, None])
        self.assertEqual(send.call_count, 2)

    def test_live_stock_rejects_bad_rows_instead_of_silently_skipping_them(self):
        for item in (
            {"customerSku": "wrong-sku", "warehouseCode": "WH-1"},
            {"customerSku": "SKU-1"},
            {"customerSku": "SKU-1", "warehouseCode": "wrong-warehouse"},
            {"customerSku": "SKU-1", "warehouseCode": "WH-1", "available": True},
            {"customerSku": "SKU-1", "warehouseCode": "WH-1", "available": "NaN"},
        ):
            with self.subTest(item=item):
                self.respond(LOGIN_RESPONSE, {"state": "000001", "data": {
                    "list": [item], "total": 1, "page": 1, "prePage": 20,
                }})
                with self.assertRaises(ERPConnectionError) as error:
                    self.adapter.get_stock(warehouse_code="WH-1", external_sku="SKU-1")
                self.assertEqual(error.exception.code, "erp_invalid_response")

    def test_live_stock_retries_expired_authorization_only_once(self):
        for result in (
            {"state": "000001", "data": {"list": [], "total": 0, "page": 1, "prePage": 20}},
            {"state": "000401", "msg": "上游原始信息"},
        ):
            with self.subTest(state=result["state"]):
                send = self.respond(LOGIN_RESPONSE, {"state": "000401"}, {
                    "state": "000001", "data": {"tokenType": "Bearer", "token": "new-token"},
                }, result)
                if result["state"] == "000001":
                    self.adapter.get_stock(warehouse_code="WH-1", external_sku="SKU-1")
                else:
                    with self.assertRaises(ERPConnectionError) as error:
                        self.adapter.get_stock(warehouse_code="WH-1", external_sku="SKU-1")
                    self.assertEqual(error.exception.code, "erp_stock_access_denied")
                    self.assertNotIn("上游原始信息", str(error.exception))
                self.assertEqual(send.call_count, 4)
                self.assertEqual(send.call_args.args[0].get_header("Authorization"), "Bearer new-token")

    def test_live_warehouse_query_can_be_enabled_with_legacy_setting_disabled(self):
        with patch.dict(os.environ, {
            "YUANCANG_ENABLE_WAREHOUSE_QUERY": "true",
            "YUANCANG_ENABLE_WAREHOUSE_REFRESH": "false",
        }):
            send = self.respond(LOGIN_RESPONSE, {"state": "000001", "data": {
                "list": [], "total": 0, "page": 1, "prePage": 20,
            }})
            self.assertEqual(self.adapter.get_stock(warehouse_code="WH-1").count, 0)
            self.assertEqual(send.call_count, 2)

    def test_live_warehouse_query_uses_legacy_value_only_when_new_setting_is_blank(self):
        with patch.dict(os.environ, {"YUANCANG_ENABLE_WAREHOUSE_REFRESH": "true"}, clear=True):
            self.assertTrue(warehouse_query_enabled())
        for setting, expected in (("", True), ("false", False)):
            with self.subTest(setting=setting), patch.dict(os.environ, {
                "YUANCANG_ENABLE_WAREHOUSE_QUERY": setting,
                "YUANCANG_ENABLE_WAREHOUSE_REFRESH": "true",
            }):
                self.assertEqual(warehouse_query_enabled(), expected)

class InventoryConnectionApiTests(APITestCase):
    list_url = "/api/inventory/connections/"

    def setUp(self):
        user_model = get_user_model()
        self.role = Role.objects.create(code="connection_operator", name="连接管理员")
        self.user = user_model.objects.create(
            username="connection_operator", status=user_model.Status.ACTIVE, role=self.role,
        )
        self.permissions = {
            action: Permission.objects.create(code=code, name=action)
            for action, code in (
                ("view", "inventory_settings.view"),
                ("manage", "inventory.manage_connections"),
                ("test", "inventory.test_connections"),
            )
        }
        self.role.permissions.set(self.permissions.values())
        self.client.force_authenticate(self.user)
        self.provider = InventoryProvider.objects.create(code="yuancang", name="元仓")
        self.connection = InventoryConnection.objects.create(
            provider=self.provider, code="main", name="元仓主账号",
            adapter="yuancang", credential_profile="thailand",
        )
        self.detail_url = f"{self.list_url}{self.connection.pk}/"
        self.test_url = f"{self.detail_url}test/"

    def test_create_and_update_use_a_reference_only(self):
        response = self.client.post(self.list_url, {
            "provider_id": self.provider.pk, "code": "secondary", "name": "备用连接",
            "adapter": "yuancang", "credential_profile": "default",
        }, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["data"]["credential_profile"], "default")
        self.assertEqual(
            self.client.post(self.list_url, {
                "provider_id": self.provider.pk, "code": "secondary", "name": "重复",
                "adapter": "yuancang", "credential_profile": "default",
            }, format="json").status_code,
            400,
        )
        response = self.client.patch(self.detail_url, {"credential_profile": "secondary"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get(self.detail_url).json()["data"]["credential_profile"], "secondary")
        self.assertEqual(
            OperationLog.objects.get(action="inventory_connections.update").changes,
            {"credential_profile_changed": True},
        )
        self.assertEqual(
            self.client.patch(self.detail_url, {"app_secret": "should-not-save"}, format="json").status_code,
            400,
        )

    @patch("apps.overseas_warehouse.services.connection.get_adapter")
    def test_test_permission_is_separate_and_empty_result_is_audited(self, get_adapter):
        self.role.permissions.set([self.permissions["manage"]])
        self.assertEqual(self.client.post(self.test_url).status_code, 403)
        get_adapter.assert_not_called()
        self.role.permissions.set([self.permissions["test"]])
        get_adapter.return_value.check_connection.return_value = 0
        response = self.client.post(self.test_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"], {"warehouse_count": 0})
        self.assertEqual(self.client.get(self.detail_url).status_code, 403)
        self.assertEqual(
            OperationLog.objects.get(action="inventory_connections.test").changes,
            {"warehouse_count": 0},
        )

    @patch("apps.overseas_warehouse.services.connection.get_adapter")
    def test_disabled_provider_stops_request_and_external_failure_is_audited(self, get_adapter):
        self.provider.is_active = False
        self.provider.save(update_fields=["is_active"])
        response = self.client.post(self.test_url)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["errors"]["code"], "erp_connection_disabled")
        get_adapter.assert_not_called()
        self.provider.is_active = True
        self.provider.save(update_fields=["is_active"])
        get_adapter.return_value.check_connection.side_effect = ERPConnectionError(
            "erp_timeout", "元仓接口请求超时。", status_code=504,
        )
        response = self.client.post(self.test_url)
        self.assertEqual(response.status_code, 504)
        self.assertTrue(OperationLog.objects.filter(
            action="inventory_connections.test", result=OperationLog.Result.FAILED,
            failure_code="erp_timeout",
        ).exists())
