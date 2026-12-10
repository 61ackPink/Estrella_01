"""
-*- coding: utf-8 -*-
@File  : test_01_stock_first_page_api.py
@Author: 61ackPink
@Time  : 2026/12/01
@Desc  : 验证库存查询与元仓响应边界
"""

import json
import os
from io import BytesIO
from unittest.mock import patch

from cryptography.fernet import Fernet
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.overseas_warehouse.models import DisabledWarehouse, InventoryDefaults, OverseasWarehouseConnection
from apps.overseas_warehouse.providers.yc.api.client import _TOKEN_CACHE
from apps.overseas_warehouse.providers.yc.api.endpoints import (
    LOGIN_PATH, PRODUCT_DETAIL_PATH, PRODUCT_LIST_PATH, STOCK_PATH,
)
from apps.overseas_warehouse.services.bundle_mapping_service import save_bundle_mapping
from apps.overseas_warehouse.services.connection_service import create_connection, update_connection
from apps.overseas_warehouse.tests.warehouse_fixtures import seed_synced_warehouses
from apps.rbac.models import Permission, Role
from apps.users.models import User
from apps.users.services.token_service import create_access_token


URL = "/api/inventory-old/stock/"
WAREHOUSE_STOCK_URL = "/api/inventory-old/stock/all/"
BUNDLE_STOCK_URL = "/api/inventory-old/bundles/"
BUNDLE_DETAIL_URL = "/api/inventory-old/bundle-detail/"
SECRET = "test-secret-never-log"
TOKEN = "test-upstream-token"
IMAGE_URL = "https://images.example.com/demo.jpg"


def supplier(data, state="000001"):
    """构造会由真实元仓客户端解析的模拟 HTTP 返回。"""
    return BytesIO(json.dumps({"state": state, "msg": SECRET, "data": data}).encode("utf-8"))


def stock_data(rows, *, count=None, page=1, page_size=20):
    """用元仓的字段名生成指定页，也可指定总数来模拟异常分页。"""
    return {"list": rows, "page": page, "prePage": page_size, "total": len(rows) if count is None else count}


class StockAPITests(TestCase):
    """使用真实 JWT、隔离数据库和模拟元仓请求验证接口。"""

    def setUp(self):
        """准备启用连接、可查看库存的普通账号和隔离的 Token 缓存。"""
        _TOKEN_CACHE.clear()
        self.addCleanup(_TOKEN_CACHE.clear)
        self.enterContext(patch.dict(os.environ, {
            "OVERSEAS_WAREHOUSE_CREDENTIAL_KEY": Fernet.generate_key().decode(),
        }))
        self.connection = create_connection(
            provider_code="yc", name="库存测试账号", app_key="example-key", app_secret=SECRET,
        )
        seed_synced_warehouses(self.connection, {"warehouse_code": "055", "site_code": "TH", "name": "测试仓"})
        role = Role.objects.create(name="库存查看", code="inventory_reader")
        role.permissions.add(Permission.objects.create(name="查看库存", code="inventory.view"))
        role.permissions.add(Permission.objects.create(name="查看组合", code="inventory_bundles.view"))
        self.viewer = User.objects.create(username="stock-viewer", role=role, status=User.Status.ACTIVE)
        self.client = APIClient()
        self.authenticate(self.viewer)
        self.opener = self.enterContext(patch(
            "apps.overseas_warehouse.providers.yc.api.client.build_opener",
        )).return_value.open

    def authenticate(self, user):
        """为测试请求签发项目 JWT，让正式权限类判断访问权限。"""
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {create_access_token(user)}")

    def get_stock(self, code="055", **pagination):
        """保留仓库编码的前导零，按测试需要传入分页参数。"""
        return self.client.get(URL, {"connection_id": self.connection.pk, "warehouse_code": code, **pagination})

    def mock_upstream(self, *responses):
        """模拟授权和库存请求，仓库清单从测试数据库读取。"""
        self.opener.side_effect = [
            supplier({"token": TOKEN, "tokenType": "Bearer"}),
            *responses,
        ]

    def get_warehouse_stock(self, **query):
        """通过整仓接口读取测试仓，可附加错误参数来检查校验。"""
        return self.client.get(WAREHOUSE_STOCK_URL, {
            "connection_id": self.connection.pk, "warehouse_code": "055", **query,
        })

    def get_product_detail(self, customer_sku="SKU-001"):
        """模拟从当前库存行打开详情，只提交连接和客户 SKU。"""
        return self.client.get(f"/api/inventory-old/connections/{self.connection.pk}/product-detail/", {
            "customer_sku": customer_sku,
        })

    def test_product_detail_preserves_sku_and_only_requests_product_data(self):
        """库存查看用户可按原始 SKU 查商品，返回图片和仓库实测规格。"""
        sku = "SKU/001+BLUE"
        self.mock_upstream(supplier({
            "customerSku": sku, "productCnName": "样品", "refCostPrice": SECRET,
            "productImages": [IMAGE_URL, "http://images.example.com/unsafe.jpg"],
            "productSpecs": {
                "length": 99, "width": 88, "weigh": 77,
                "wmsSpecs": {"length": 10.5, "width": " ", "weigh": 0, "packageWeigh": "21.50"},
            },
        }))
        response = self.get_product_detail(sku)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"], {
            "customer_sku": sku, "name": "样品", "images": [IMAGE_URL],
            "specifications": {
                "length": "10.5", "width": None, "height": None, "weight": "0",
                "package_length": None, "package_width": None, "package_height": None, "package_weight": "21.50",
            },
        })
        self.assertNotIn(SECRET, response.content.decode())
        self.assertEqual(self.opener.call_count, 2)
        request = self.opener.call_args.args[0]
        self.assertTrue(request.full_url.endswith(PRODUCT_DETAIL_PATH))
        self.assertEqual(json.loads(request.data), {"customerSku": sku})

    def test_product_detail_leaves_unmeasured_warehouse_specifications_empty(self):
        """仓库规格为空时，各项返回 null，外层的商品资料不补进来。"""
        no_measurements = (
            None, {"length": 99}, {"length": 99, "wmsSpecs": None},
            {"length": 99, "wmsSpecs": []}, {"length": 99, "wmsSpecs": {}},
        )
        for product_specs in no_measurements:
            with self.subTest(product_specs=product_specs):
                _TOKEN_CACHE.clear()
                self.mock_upstream(supplier({"customerSku": "SKU-001", "productSpecs": product_specs}))
                response = self.get_product_detail()
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["data"]["specifications"], dict.fromkeys((
                    "length", "width", "height", "weight",
                    "package_length", "package_width", "package_height", "package_weight",
                )))

    def test_product_detail_distinguishes_missing_product_from_bad_provider_response(self):
        """实测的不存在状态返回 404，错 SKU 或上游故障返回可读的安全错误。"""
        for payload, upstream_state, expected_status, expected_code in (
            (None, "013002", 404, "product_not_found"),
            ({"customerSku": "OTHER"}, "000001", 502, "yc_invalid_product_detail"),
            (None, "000403", 502, "yc_product_detail_forbidden"),
        ):
            with self.subTest(expected_code=expected_code):
                _TOKEN_CACHE.clear()
                self.mock_upstream(supplier(payload, state=upstream_state))
                response = self.get_product_detail()
                self.assertEqual(response.status_code, expected_status)
                self.assertEqual(response.json()["errors"]["code"], expected_code)
                self.assertNotIn(SECRET, response.content.decode())

    def test_product_detail_validates_inputs_and_permissions_before_calling_provider(self):
        """空 SKU、停用连接和无权限账号都在本地挡住。"""
        self.assertEqual(self.get_product_detail(" ").status_code, 400)
        OverseasWarehouseConnection.objects.filter(pk=self.connection.pk).update(is_active=False)
        self.assertEqual(self.get_product_detail().json()["errors"]["code"], "connection_inactive")
        self.viewer.role.permissions.clear()
        self.assertEqual(self.get_product_detail().status_code, 403)
        self.opener.assert_not_called()

    def test_product_detail_discards_response_when_connection_changes(self):
        """元仓返回前连接被停用时，浏览器收不到旧商品资料。"""
        def reply(request, **_options):
            """先放行授权，再模拟查询过程中连接变更。"""
            if request.full_url.endswith(LOGIN_PATH):
                return supplier({"token": TOKEN, "tokenType": "Bearer"})
            OverseasWarehouseConnection.objects.filter(pk=self.connection.pk).update(is_active=False)
            return supplier({"customerSku": "SKU-001", "productCnName": "旧账号商品"})

        self.opener.side_effect = reply
        response = self.get_product_detail()
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["errors"]["code"], "connection_changed")
        self.assertNotIn("旧账号商品", response.content.decode())

    def mock_stock_rows(self, count):
        """生成顺序可验证的库存明细，并保留一条重复 SKU 来检查合并规则。"""
        return [
            {"warehouseCode": "055", "customerSku": f"SKU-{max(0, index - 1)}", "inventory": index}
            for index in range(count)
        ]

    def test_bundle_stock_list_reads_only_current_page_and_reuses_shared_component(self):
        """同页两个组合共用 A，只按两个去重后的 SKU 查一次库存。"""
        for sku, quantities in (
            ("SET-001", {"A": 2, "B": 3}),
            ("SET-002", {"A": 1}),
            ("SET-003", {"C": 1}),
        ):
            save_bundle_mapping(self.connection.pk, {
                "external_id": sku, "bundle_sku": sku, "name": sku, "required_quantities": quantities,
                "image_url": IMAGE_URL if sku == "SET-001" else None,
            })

        self.mock_upstream(supplier(stock_data([
            {"warehouseCode": "055", "customerSku": "A", "available": 11},
            {"warehouseCode": "055", "customerSku": "B", "available": 8},
        ], page_size=100)))

        query = {"connection_id": self.connection.pk, "warehouse_code": "055", "page_size": 2}
        response = self.client.get(BUNDLE_STOCK_URL, query)
        self.assertEqual(response.status_code, 200)
        result = response.json()["data"]

        self.assertEqual(result["warehouse"]["warehouse_code"], "055")
        self.assertEqual((result["page"], result["page_size"]), (1, 2))
        self.assertEqual((result["count"], result["total_pages"]), (3, 2))
        self.assertEqual([
            (row["bundle_sku"], row["available_quantity"]) for row in result["results"]
        ], [("SET-001", 2), ("SET-002", 11)])
        self.assertEqual([row["image_url"] for row in result["results"]], [IMAGE_URL, None])
        self.assertTrue(all(row["bundle_id"] for row in result["results"]))
        self.assertEqual(self.opener.call_count, 2)
        self.assertEqual(json.loads(self.opener.call_args.args[0].data), {
            "warehouseCode": "055", "page": 1, "prePage": 100, "customerSku": ["A", "B"],
        })

        # 第二页只查 C。元仓没有 C 的库存记录时，这一页的组合按 0 套返回。
        self.opener.reset_mock()
        self.opener.side_effect = [supplier(stock_data([], page_size=100))]
        response = self.client.get(BUNDLE_STOCK_URL, {**query, "page": 2})
        self.assertEqual(response.status_code, 200)
        second = response.json()["data"]
        self.assertEqual(second["page"], 2)
        self.assertEqual([
            (row["bundle_sku"], row["available_quantity"]) for row in second["results"]
        ], [("SET-003", 0)])
        self.assertEqual(self.opener.call_count, 1)
        self.assertEqual(json.loads(self.opener.call_args.args[0].data)["customerSku"], ["C"])

    def test_bundle_detail_returns_local_images_and_current_warehouse_quantities(self):
        """详情只查所点组合的子件，用同一份库存返回子件数量和可组套数。"""
        bundle = save_bundle_mapping(self.connection.pk, {
            "external_id": "42", "bundle_sku": "SET-001", "name": "测试组合", "image_url": IMAGE_URL,
            "required_quantities": {"B": 3, "A": 2}, "item_image_urls": {"A": IMAGE_URL},
        })
        query = {"connection_id": self.connection.pk, "warehouse_code": "055", "bundle_id": bundle.pk}
        self.mock_upstream(
            supplier(stock_data([
                {"warehouseCode": "055", "customerSku": "A", "available": 11.5},
                {"warehouseCode": "055", "customerSku": "B", "available": 8},
            ], page_size=100)),
            supplier(stock_data([
                {"warehouseCode": "055", "customerSku": "A", "available": -3},
            ], page_size=100)),
        )

        response = self.client.get(BUNDLE_DETAIL_URL, query)
        self.assertEqual(response.status_code, 200)
        data = response.json()["data"]
        self.assertEqual(data["warehouse"]["warehouse_code"], "055")
        self.assertEqual((data["bundle_id"], data["image_url"], data["available_quantity"]), (bundle.pk, IMAGE_URL, 2))
        self.assertEqual(data["items"], [
            {"customer_sku": "A", "required_quantity": 2, "available_quantity": 11, "image_url": IMAGE_URL},
            {"customer_sku": "B", "required_quantity": 3, "available_quantity": 8, "image_url": None},
        ])
        self.assertEqual(self.opener.call_count, 2)
        self.assertEqual(json.loads(self.opener.call_args.args[0].data)["customerSku"], ["A", "B"])

        response = self.client.get(BUNDLE_DETAIL_URL, query)
        data = response.json()["data"]
        self.assertEqual(data["available_quantity"], 0)
        self.assertEqual([item["available_quantity"] for item in data["items"]], [0, 0])
        self.assertEqual(self.opener.call_count, 3)

    def test_bundle_detail_checks_connection_warehouse_and_permission_before_upstream(self):
        """详情不能拿其他连接的组合查库存，也不能绕过仓库开关和查看权限。"""
        other_connection = create_connection(
            provider_code="yc", name="另一个组合账号", app_key="another-key", app_secret=SECRET,
        )
        bundle = save_bundle_mapping(other_connection.pk, {
            "external_id": "42", "bundle_sku": "SET-001", "name": "测试组合", "required_quantities": {"A": 2},
        })
        query = {"connection_id": self.connection.pk, "warehouse_code": "055", "bundle_id": bundle.pk}
        response = self.client.get(BUNDLE_DETAIL_URL, query)
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["errors"]["code"], "bundle_not_found")
        self.assertEqual(self.client.get(BUNDLE_DETAIL_URL, {**query, "bundle_id": 0}).status_code, 400)
        self.assertEqual(self.client.get(BUNDLE_DETAIL_URL, {**query, "warehouse_code": "999"}).status_code, 400)
        DisabledWarehouse.objects.create(connection=self.connection, warehouse_code="055")
        self.assertEqual(self.client.get(BUNDLE_DETAIL_URL, query).status_code, 400)
        self.authenticate(User.objects.create(username="no-inventory", status=User.Status.ACTIVE))
        self.assertEqual(self.client.get(BUNDLE_DETAIL_URL, query).status_code, 403)
        self.opener.assert_not_called()

    def test_bundle_stock_list_with_no_local_bundles_skips_provider(self):
        """该账号还没有组合数据时，返回空列表，元仓不会收到库存请求。"""
        other_connection = create_connection(
            provider_code="yc", name="另一个组合账号", app_key="another-key", app_secret=SECRET,
        )
        save_bundle_mapping(other_connection.pk, {
            "external_id": "OTHER-1", "bundle_sku": "OTHER-1", "name": "其他账号商品",
            "required_quantities": {"A": 1},
        })
        response = self.client.get(BUNDLE_STOCK_URL, {
            "connection_id": self.connection.pk, "warehouse_code": "055",
        })
        self.assertEqual(response.status_code, 200)
        result = response.json()["data"]
        self.assertEqual((result["page"], result["page_size"]), (1, 20))
        self.assertEqual(result["count"], 0)
        self.assertEqual(result["results"], [])
        self.opener.assert_not_called()

    def test_bundle_stock_list_validates_query_and_bundle_permission(self):
        """参数错误、仓库不可用或用户没有查看权限时，不向元仓请求库存。"""
        query = {"connection_id": self.connection.pk, "warehouse_code": "055"}
        self.assertEqual(self.client.get(BUNDLE_STOCK_URL, {"connection_id": self.connection.pk}).status_code, 400)
        self.assertEqual(self.client.get(BUNDLE_STOCK_URL, {**query, "page": 0}).status_code, 400)

        DisabledWarehouse.objects.create(connection=self.connection, warehouse_code="055")
        response = self.client.get(BUNDLE_STOCK_URL, query)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["errors"]["code"], "warehouse_inactive")

        self.client.credentials()
        self.assertEqual(self.client.get(BUNDLE_STOCK_URL, query).status_code, 401)
        self.viewer.role.permissions.clear()
        self.authenticate(self.viewer)
        self.assertEqual(self.client.get(BUNDLE_STOCK_URL, query).status_code, 403)
        self.opener.assert_not_called()

    def test_bundle_and_inventory_permissions_are_independent_and_can_read_warehouse_options(self):
        """两项权限各自控制业务查询，任一权限都可以读取共用选项。"""
        bundle = save_bundle_mapping(self.connection.pk, {
            "external_id": "42", "bundle_sku": "SET-001", "name": "权限测试组合", "required_quantities": {},
        })
        query = {"connection_id": self.connection.pk, "warehouse_code": "055"}
        warehouse_options_url = f"/api/inventory-old/connections/{self.connection.pk}/warehouses/"
        detail_query = {**query, "bundle_id": bundle.pk}
        self.viewer.role.permissions.set(Permission.objects.filter(code="inventory.view"))
        self.assertEqual(self.client.get("/api/inventory-old/options/").status_code, 200)
        self.assertEqual(self.client.get(warehouse_options_url).status_code, 200)
        self.assertEqual(self.client.get(BUNDLE_STOCK_URL, query).status_code, 403)
        self.assertEqual(self.client.get(BUNDLE_DETAIL_URL, detail_query).status_code, 403)

        self.viewer.role.permissions.set(Permission.objects.filter(code="inventory_bundles.view"))
        self.assertEqual(self.client.get("/api/inventory-old/options/").status_code, 200)
        self.assertEqual(self.client.get(warehouse_options_url).status_code, 200)
        self.assertEqual(self.client.get(BUNDLE_STOCK_URL, query).status_code, 200)
        self.assertEqual(self.client.get(BUNDLE_DETAIL_URL, detail_query).status_code, 200)
        self.assertEqual(self.client.get(URL, query).status_code, 403)
        self.assertEqual(self.client.get(WAREHOUSE_STOCK_URL, query).status_code, 403)
        self.assertEqual(self.get_product_detail().status_code, 403)
        self.opener.assert_not_called()

    def test_warehouse_stock_reads_three_pages_without_upstream_warehouse_lookup(self):
        """230 条库存合成一次响应，保留元仓顺序和同 SKU 的明细。"""
        rows = self.mock_stock_rows(230)
        stock_pages = [
            supplier(stock_data(rows[start:start + 100], count=230, page=page, page_size=100))
            for page, start in enumerate(range(0, 230, 100), start=1)
        ]
        self.mock_upstream(*stock_pages, supplier(stock_data([
            {"customerSku": "SKU-0", "productImages": [IMAGE_URL]},
        ], page_size=100)))
        response = self.get_warehouse_stock()
        self.assertEqual(response.status_code, 200)
        data = response.json()["data"]
        self.assertEqual(set(data), {"connection_id", "warehouse", "fetched_at", "count", "results"})
        self.assertEqual(data["count"], 230)
        self.assertEqual([row["total_quantity"] for row in data["results"]], [str(i) for i in range(230)])
        self.assertEqual([row["external_sku"] for row in data["results"][:2]], ["SKU-0", "SKU-0"])
        self.assertEqual([row["image_url"] for row in data["results"][:2]], [IMAGE_URL, IMAGE_URL])
        requests = [call.args[0] for call in self.opener.call_args_list]
        self.assertTrue(requests[0].full_url.endswith(LOGIN_PATH))
        self.assertEqual([json.loads(request.data) for request in requests[1:4]], [
            {"warehouseCode": "055", "page": page, "prePage": 100} for page in (1, 2, 3)
        ])
        self.assertEqual(len(requests), 5)
        self.assertTrue(requests[4].full_url.endswith(PRODUCT_LIST_PATH))

    def test_warehouse_stock_stops_after_first_page_for_empty_or_large_warehouse(self):
        """空仓正常返回，超过整仓上限时只查第一页就提示改用分页。"""
        self.mock_upstream(supplier(stock_data([], page_size=100)))
        response = self.get_warehouse_stock()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"]["results"], [])
        self.assertEqual(self.opener.call_count, 2)

        _TOKEN_CACHE.clear()
        self.opener.reset_mock()
        self.mock_upstream(supplier(stock_data(self.mock_stock_rows(100), count=1001, page_size=100)))
        response = self.get_warehouse_stock()
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["errors"]["code"], "stock_full_limit_exceeded")
        self.assertEqual(self.opener.call_count, 2)

    def test_warehouse_stock_discards_partial_data_if_later_page_fails_or_total_changes(self):
        """第二页报错或总数变化时，已经读到的第一页不能当作整仓返回。"""
        first_page = self.mock_stock_rows(100)
        for second_page, upstream_status, expected_status, expected_code in (
            ({}, "000403", 502, "yc_stock_forbidden"),
            (stock_data(first_page[:2], count=102, page=2, page_size=100), "000001", 409, "stock_total_changed"),
        ):
            with self.subTest(expected_code=expected_code):
                _TOKEN_CACHE.clear()
                self.mock_upstream(
                    supplier(stock_data(first_page, count=101, page_size=100)),
                    supplier(second_page, state=upstream_status),
                )
                response = self.get_warehouse_stock()
                self.assertEqual(response.status_code, expected_status)
                self.assertEqual(response.json()["errors"]["code"], expected_code)
                self.assertNotIn("SKU-0", response.content.decode())

    def test_warehouse_stock_checks_parameters_permissions_and_warehouse_switch(self):
        """没有库存权限、传入页码或请求禁用仓时，均不会请求元仓。"""
        self.assertEqual(self.get_warehouse_stock(page=1).status_code, 400)
        DisabledWarehouse.objects.create(connection=self.connection, warehouse_code="055")
        self.assertEqual(self.get_warehouse_stock().json()["errors"]["code"], "warehouse_inactive")
        self.client.credentials()
        self.assertEqual(self.get_warehouse_stock().status_code, 401)
        self.opener.assert_not_called()

    def test_loads_first_page_from_selected_warehouse_using_same_token(self):
        """只请求所选仓的一页，返回普通库存字段，并保留空值与同 SKU 明细。"""
        row = {
            "warehouseCode": "055", "siteCode": "TH", "customerSku": "SKU-A", "customerSkuName": "测试商品",
            "inventory": "12.50", "available": 0, "prepare": 0, "transfer": 6, "ownerName": SECRET,
        }
        self.mock_upstream(
            supplier(stock_data([row, {**row, "available": 2, "prepare": "4.50"}])),
            supplier(stock_data([{"customerSku": "SKU-A", "productImages": [IMAGE_URL]}], page_size=100)),
        )
        response = self.get_stock()
        self.assertEqual(response.status_code, 200)
        data = response.json()["data"]
        self.assertEqual(data["warehouse"], {"warehouse_code": "055", "site_code": "TH", "name": "测试仓"})
        self.assertEqual((data["count"], data["page"], data["page_size"], data["total_pages"]), (2, 1, 20, 1))
        self.assertTrue(data["fetched_at"])
        self.assertEqual(data["results"][0], {
            "external_sku": "SKU-A", "product_name": "测试商品", "total_quantity": "12.50",
            "available_quantity": "0", "in_transit_quantity": "0", "waiting_for_shelf_quantity": None,
            "image_url": IMAGE_URL,
        })
        self.assertEqual(data["results"][1]["available_quantity"], "2")
        self.assertEqual(data["results"][1]["in_transit_quantity"], "4.50")
        requests = [call.args[0] for call in self.opener.call_args_list]
        for request, path in zip(requests, (LOGIN_PATH, STOCK_PATH, PRODUCT_LIST_PATH), strict=True):
            self.assertTrue(request.full_url.endswith(path))
        self.assertEqual(json.loads(requests[-2].data), {"warehouseCode": "055", "page": 1, "prePage": 20})
        self.assertEqual(requests[-1].get_header("Authorization"), f"Bearer {TOKEN}")
        self.assertNotIn(SECRET, response.content.decode())
        self.assertNotIn(TOKEN, response.content.decode())

    def test_warehouse_stock_matches_images_across_product_pages(self):
        """在商品第二页也能找到图，缺少头程在途和不可直接展示的图片返回空值。"""
        rows = [{"warehouseCode": "055", "customerSku": sku, "transfer": 5} for sku in ("A", "B")]
        first_products = [{"customerSku": "A", "productImages": ["http://images.example.com/a.jpg"]}]
        first_products.extend({"customerSku": f"other-{index}"} for index in range(99))
        self.mock_upstream(
            supplier(stock_data(rows, page_size=100)),
            supplier(stock_data(first_products, page_size=100, count=101)),
            supplier(stock_data([{"customerSku": "B", "productImages": [IMAGE_URL]}], page=2, page_size=100, count=101)),
        )
        response = self.get_warehouse_stock()
        self.assertEqual(response.status_code, 200)
        self.assertEqual([(row["image_url"], row["in_transit_quantity"]) for row in response.json()["data"]["results"]], [
            (None, None), (IMAGE_URL, None),
        ])

    def test_warehouse_stock_keeps_available_quantity_if_product_list_fails(self):
        """商品权限失败时，库存和头程在途照常返回。"""
        self.mock_upstream(
            supplier(stock_data([{"warehouseCode": "055", "customerSku": "A", "available": 3, "prepare": 2}], page_size=100)),
            supplier({}, state="000403"),
        )
        response = self.get_warehouse_stock()
        self.assertEqual(response.status_code, 200)
        row = response.json()["data"]["results"][0]
        self.assertEqual((row["image_url"], row["available_quantity"], row["in_transit_quantity"]), (None, "3", "2"))

    def test_denies_disabled_connection_and_warehouse_without_sending_erp_request(self):
        """停用连接或仓库时直接拒绝，连真实 ERP 请求也无需发送。"""
        DisabledWarehouse.objects.create(connection=self.connection, warehouse_code="055")
        self.assertEqual(self.get_stock().json()["errors"]["code"], "warehouse_inactive")
        update_connection(connection_id=self.connection.pk, is_active=False)
        self.assertEqual(self.get_stock().json()["errors"]["code"], "connection_inactive")
        self.opener.assert_not_called()

    def test_unknown_warehouse_is_rejected_without_upstream_call(self):
        """仓库不在本地开通清单时，直接拒绝库存查询。"""
        response = self.get_stock("008")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["errors"]["code"], "warehouse_not_available")
        self.opener.assert_not_called()

    def test_bad_upstream_page_is_not_reported_as_empty_stock(self):
        """错误分页或不同仓的数据要报错，真实零条则返回正常空结果。"""
        wrong_warehouse = {"warehouseCode": "008", "siteCode": "MY", "customerSku": "A"}
        for upstream in (stock_data([], count=20), stock_data([wrong_warehouse])):
            with self.subTest(upstream=upstream):
                _TOKEN_CACHE.clear()
                self.mock_upstream(supplier(upstream))
                response = self.get_stock()
                self.assertEqual(response.status_code, 502)
                self.assertEqual(response.json()["errors"]["code"], "yc_invalid_stock_response")
        _TOKEN_CACHE.clear()
        self.mock_upstream(supplier(stock_data([])))
        empty = self.get_stock()
        self.assertEqual(empty.status_code, 200)
        self.assertEqual(empty.json()["data"]["results"], [])

    def test_stock_permission_and_parameters_are_checked_before_erp(self):
        """区分库存权限和配置权限，错误参数在请求元仓之前拦住。"""
        for query in (
            "page=0", "page=-1", "page=2.5", "page=2147483648", "page=", "page_size=0", "page_size=101",
            "page_size=", "page=1&page=2", "warehouse_code=008", "keyword=SKU-A",
        ):
            with self.subTest(query=query):
                url = f"{URL}?connection_id={self.connection.pk}&warehouse_code=055&{query}"
                self.assertEqual(self.client.get(url).status_code, 400)
        self.client.credentials()
        self.assertEqual(self.get_stock().status_code, 401)
        role = Role.objects.create(name="配置管理", code="warehouse_manager")
        role.permissions.add(Permission.objects.create(
            name="管理连接", code="overseas_warehouse.manage_connections",
        ))
        other = User.objects.create(username="stock-non-viewer", status=User.Status.ACTIVE, role=role)
        self.authenticate(other)
        self.assertEqual(self.get_stock().status_code, 403)
        self.opener.assert_not_called()

    def test_reads_requested_page_and_short_last_page(self):
        """直接查第 2 页和末页，前面的库存页不需要先拉一遍。"""
        for page, skus in ((2, ["SKU-C", "SKU-D"]), (3, ["SKU-E"])):
            with self.subTest(page=page):
                _TOKEN_CACHE.clear()
                self.opener.reset_mock()
                rows = [{"warehouseCode": "055", "customerSku": sku} for sku in skus]
                self.mock_upstream(
                    supplier(stock_data(rows, count=5, page=page, page_size=2)),
                    supplier(stock_data([], page_size=100)),
                )
                response = self.get_stock(page=page, page_size=2)
                self.assertEqual(response.status_code, 200)
                data = response.json()["data"]
                self.assertEqual((data["count"], data["page"], data["page_size"], data["total_pages"]), (5, page, 2, 3))
                self.assertEqual([row["external_sku"] for row in data["results"]], skus)
                self.assertEqual(self.opener.call_count, 3)
                request = self.opener.call_args_list[1].args[0]
                self.assertTrue(request.full_url.endswith(STOCK_PATH))
                self.assertEqual(json.loads(request.data), {"warehouseCode": "055", "page": page, "prePage": 2})

    def test_distinguishes_out_of_range_from_wrong_upstream_page(self):
        """正常的越界空页返回 404，元仓回错页时返回上游错误。"""
        for upstream, status_code, error_code in (
            (stock_data([], count=5, page=4, page_size=2), 404, "stock_page_out_of_range"),
            (stock_data([], count=0, page=4, page_size=2), 404, "stock_page_out_of_range"),
            (stock_data([], count=0, page=1, page_size=2), 502, "yc_invalid_stock_response"),
        ):
            with self.subTest(upstream=upstream):
                _TOKEN_CACHE.clear()
                self.mock_upstream(supplier(upstream))
                response = self.get_stock(page=4, page_size=2)
                self.assertEqual(response.status_code, status_code)
                self.assertEqual(response.json()["errors"]["code"], error_code)

    def test_reports_stock_permission_denial_without_returning_supplier_message(self):
        """供应商拒绝读取库存时，使用库存专属错误，不透传供应商消息。"""
        self.mock_upstream(supplier({}, state="000403"))
        response = self.get_stock()
        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.json()["errors"]["code"], "yc_stock_forbidden")
        self.assertNotIn(SECRET, response.content.decode())

    def test_stock_connection_options_are_local_and_skip_disabled_accounts(self):
        """连接列表只需要本地普通资料，唯一启用账号可直接选中。"""
        other = create_connection(
            provider_code="yc", name="停用账号", app_key="other-key", app_secret=SECRET, is_active=False,
        )
        url = "/api/inventory-old/options/"
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"], {
            "connections": [{"id": self.connection.pk, "name": "库存测试账号", "provider_code": "yc"}],
            "default_connection_id": self.connection.pk,
        })
        InventoryDefaults.objects.create(default_connection=other)
        self.assertIsNone(self.client.get(url).json()["data"]["default_connection_id"])
        self.assertNotIn(SECRET, response.content.decode())
        self.opener.assert_not_called()

    def test_stock_connection_options_respect_saved_account_with_multiple_choices(self):
        """多个启用账号只有在保存默认值时自动选中。"""
        other = create_connection(provider_code="yc", name="备用账号", app_key="other-key", app_secret=SECRET)
        url = "/api/inventory-old/options/"
        self.assertIsNone(self.client.get(url).json()["data"]["default_connection_id"])
        InventoryDefaults.objects.create(default_connection=other)
        selected = self.client.get(url).json()["data"]
        self.assertEqual(len(selected["connections"]), 2)
        self.assertEqual(selected["default_connection_id"], other.pk)
        self.opener.assert_not_called()

    def test_warehouse_options_filter_disabled_and_resolve_defaults_from_selected_account(self):
        """只返回启用仓，默认地区只有一仓时自动选中，禁用旧默认仓后保留地区。"""
        DisabledWarehouse.objects.create(connection=self.connection, warehouse_code="008")
        seed_synced_warehouses(
            self.connection,
            {"warehouse_code": "055", "name": "泰国仓", "site_code": "TH"},
            {"warehouse_code": "008", "name": "马来仓", "site_code": "MY"},
            {"warehouse_code": "009", "name": "马来备用仓", "site_code": "MY"},
            {"warehouse_code": "099", "is_available": False},
        )
        url = f"/api/inventory-old/connections/{self.connection.pk}/warehouses/"
        # 地区是 MY，但 008 已禁用。先验证历史默认值不会自动换成 009。
        OverseasWarehouseConnection.objects.filter(pk=self.connection.pk).update(
            default_site_code="MY", default_warehouse_code="008",
        )
        result = self.client.get(url).json()["data"]
        self.assertEqual(result, {
            "connection_id": self.connection.pk,
            "warehouses": [
                {"warehouse_code": "009", "name": "马来备用仓", "site_code": "MY"},
                {"warehouse_code": "055", "name": "泰国仓", "site_code": "TH"},
            ],
            "synced_at": timezone.localtime(self.connection.warehouses_synced_at).isoformat(),
            "default_site_code": "MY",
            "default_warehouse_code": None,
        })
        OverseasWarehouseConnection.objects.filter(pk=self.connection.pk).update(default_warehouse_code=None)
        self.assertEqual(self.client.get(url).json()["data"]["default_warehouse_code"], "009")
        OverseasWarehouseConnection.objects.filter(pk=self.connection.pk).update(default_warehouse_code="009")
        self.assertEqual(self.client.get(url).json()["data"]["default_warehouse_code"], "009")
        self.opener.assert_not_called()

    def test_warehouse_options_choose_single_warehouse_and_do_not_query_stock(self):
        """没保存默认值但只剩一个仓时直接给默认仓，接口不发库存请求。"""
        url = f"/api/inventory-old/connections/{self.connection.pk}/warehouses/"
        result = self.client.get(url).json()["data"]
        self.assertEqual((result["default_site_code"], result["default_warehouse_code"]), ("TH", "055"))
        self.opener.assert_not_called()

    def test_stock_reads_local_catalog_and_checks_current_switch(self):
        """选仓和库存都从本地确认仓库，后来禁用仓仍会马上拦住。"""
        self.mock_upstream(supplier(stock_data([], page_size=100)))
        url = f"/api/inventory-old/connections/{self.connection.pk}/warehouses/"
        self.assertEqual(self.client.get(url).json()["data"]["default_warehouse_code"], "055")
        self.assertEqual(self.get_warehouse_stock().status_code, 200)

        DisabledWarehouse.objects.create(connection=self.connection, warehouse_code="055")
        self.assertEqual(self.get_warehouse_stock().json()["errors"]["code"], "warehouse_inactive")
        self.assertEqual(self.opener.call_count, 2)
        for call, path in zip(self.opener.call_args_list, (LOGIN_PATH, STOCK_PATH), strict=True):
            self.assertTrue(call.args[0].full_url.endswith(path))

    def test_stock_rejects_a_warehouse_marked_unavailable_after_sync(self):
        """服务商撤仓后，不管页面是否已经选中了这个仓都不能查询。"""
        self.connection.synced_warehouses.update(is_available=False)
        self.assertEqual(self.get_warehouse_stock().json()["errors"]["code"], "warehouse_not_available")
        self.opener.assert_not_called()

    def test_stock_does_not_use_previous_credentials_warehouse_list(self):
        """换密后要先重新同步仓库，旧账号清单不能继续用。"""
        url = f"/api/inventory-old/connections/{self.connection.pk}/warehouses/"
        self.assertEqual(self.client.get(url).status_code, 200)
        update_connection(connection_id=self.connection.pk, app_key="replacement-key", app_secret="replacement-secret")

        options = self.client.get(url).json()["data"]
        self.assertEqual(options["warehouses"], [])
        self.assertIsNone(options["synced_at"])
        response = self.get_warehouse_stock()
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["errors"]["code"], "warehouse_catalog_not_synced")
        self.opener.assert_not_called()

    def test_stock_options_require_inventory_permission(self):
        """未登录或仅有配置权限的用户不能获取库存选项。"""
        self.client.credentials()
        account_url = "/api/inventory-old/options/"
        warehouse_url = f"/api/inventory-old/connections/{self.connection.pk}/warehouses/"
        self.assertEqual(self.client.get(account_url).status_code, 401)
        manager = Role.objects.create(name="配置管理员", code="config_manager")
        manager.permissions.add(Permission.objects.create(
            name="管理连接", code="overseas_warehouse.manage_connections",
        ))
        other = User.objects.create(username="stock-config-manager", status=User.Status.ACTIVE, role=manager)
        self.authenticate(other)
        self.assertEqual(self.client.get(account_url).status_code, 403)
        self.assertEqual(self.client.get(warehouse_url).status_code, 403)
        self.opener.assert_not_called()
