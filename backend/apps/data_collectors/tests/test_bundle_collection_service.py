"""旧版元仓组合采集服务测试。"""

import json
import os
from datetime import date
from io import BytesIO
from unittest.mock import patch

from cryptography.fernet import Fernet
from django.test import TestCase

from apps.data_collectors.services.bundle_collection_service import (
    collect_bundle_date_range,
    collect_bundle_history,
    collect_bundle_page,
)
from apps.data_collectors.services.web_account_service import save_web_account
from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.models import OverseasWarehouseConnection
from apps.overseas_warehouse.services.connection_service import create_connection


class BundleCollectionServiceTests(TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {
            "OVERSEAS_WAREHOUSE_CREDENTIAL_KEY": Fernet.generate_key().decode(),
        }))
        self.connection = create_connection(
            name="元仓采集测试", provider_code="yc", app_key="fixture-key", app_secret="fixture-secret",
        )

    def test_collect_bundle_page_reads_one_page_without_saving_bundles(self):
        """一条连接登录一次，读一页组合并合并重复子件，组合表保持原样。"""
        connection_id = self.connection.pk
        save_web_account(connection_id, "fixture-user", "fixture-password")
        with patch("apps.data_collectors.collectors.yc.client.build_opener") as opener:
            opener.return_value.open.side_effect = [
                BytesIO(b'{"state":"000001","data":{"token":"fixture-token"}}'),
                BytesIO(json.dumps({"state": "000001", "data": {
                    "page": 1, "prePage": 1, "total": 3,
                    "list": [{
                        "id": 9, "originSku": "SET-001", "originSkuName": "样例组合",
                        "createdAt": "2026-09-05 10:00:00", "updatedAt": "2026-12-03 11:00:00",
                        "imageUrls": "https://example.com/bundle.jpg",
                        "mapItemList": [
                            {"customerSku": "A", "quantity": 2, "imageUrl": "https://example.com/item.jpg"},
                            {"customerSku": "A", "quantity": 3, "imageUrl": ""},
                        ],
                    }],
                }}).encode()),
            ]
            result = collect_bundle_page(connection_id, date(2026, 9, 5), date(2026, 12, 3), page_size=1)
        self.assertEqual(result, {
            "page": 1, "page_size": 1, "count": 3, "results": [{
                "external_id": "9", "bundle_sku": "SET-001", "name": "样例组合", "required_quantities": {"A": 5},
                "image_url": "https://example.com/bundle.jpg", "item_image_urls": {"A": "https://example.com/item.jpg"},
                "source_created_at": "2026-09-05 10:00:00", "source_updated_at": "2026-12-03 11:00:00",
            }],
        })
        self.assertEqual(opener.return_value.open.call_count, 2)
        bundle_request = opener.return_value.open.call_args.args[0]
        self.assertTrue(bundle_request.full_url.endswith("/api/product/productMap/list"))
        self.assertEqual(bundle_request.get_header("Authorization"), "Bearer fixture-token")
        self.assertEqual(list(json.loads(bundle_request.data)), ["createdAt", "matchType", "searchType", "page", "prePage"])
        self.assertFalse(OverseasWarehouseConnection.objects.get(pk=connection_id).bundle_mappings.exists())

    def test_collect_bundle_page_rejects_out_of_range_dates_and_incomplete_page(self):
        """日期超出单次范围时不登录，元仓少回记录时整页报错。"""
        connection_id = self.connection.pk
        save_web_account(connection_id, "fixture-user", "fixture-password")
        with patch("apps.data_collectors.collectors.yc.client.build_opener") as opener:
            with self.assertRaisesRegex(ConnectionServiceError, "日期范围"):
                collect_bundle_page(connection_id, date(2026, 9, 4), date(2026, 12, 3))
            opener.assert_not_called()
            opener.return_value.open.side_effect = [
                BytesIO(b'{"state":"000001","data":{"token":"fixture-token"}}'),
                BytesIO(b'{"state":"000001","data":{"page":1,"prePage":20,"total":2,"list":[]}}'),
            ]
            with self.assertRaises(ConnectionServiceError) as result:
                collect_bundle_page(connection_id, date(2026, 9, 5), date(2026, 12, 3))
        self.assertEqual(result.exception.code, "bundle_page_invalid")

    def test_collect_bundle_date_range_reads_every_page_with_one_login(self):
        """从配置起始日开始，后续页沿用第一次网页登录的会话。"""
        connection_id = self.connection.pk
        save_web_account(connection_id, "fixture-user", "fixture-password")
        with patch("apps.data_collectors.collectors.yc.client.build_opener") as opener:
            opener.return_value.open.side_effect = [
                BytesIO(b'{"state":"000001","data":{"token":"fixture-token"}}'),
                BytesIO(b'{"state":"000001","data":{"page":1,"prePage":1,"total":2,"list":[{"id":1,"originSku":"SET-A"}]}}'),
                BytesIO(b'{"state":"000001","data":{"page":2,"prePage":1,"total":2,"list":[{"id":2,"originSku":"SET-B"}]}}'),
            ]
            result = collect_bundle_date_range(connection_id, end_date=date(2026, 12, 3), page_size=1)

        self.assertEqual((result["count"], result["page_count"]), (2, 2))
        self.assertEqual([row["external_id"] for row in result["results"]], ["1", "2"])
        requests = [call.args[0] for call in opener.return_value.open.call_args_list]
        self.assertEqual(len(requests), 3)
        self.assertTrue(requests[0].full_url.endswith("/api/user/authorization/login"))
        for page, request in enumerate(requests[1:], start=1):
            self.assertEqual(request.get_header("Authorization"), "Bearer fixture-token")
            self.assertEqual(json.loads(request.data)["page"], page)
            self.assertEqual(json.loads(request.data)["createdAt"], ["2026-09-10 00:00:00", "2026-12-03 23:59:59"])
        self.assertFalse(OverseasWarehouseConnection.objects.get(pk=connection_id).bundle_mappings.exists())

    def test_collect_bundle_date_range_rejects_changed_total_and_duplicate_records(self):
        """有漏读风险时整段失败，不把已读到的部分作为完整结果。"""
        connection_id = self.connection.pk
        save_web_account(connection_id, "fixture-user", "fixture-password")
        for total, external_id, code in (
            (3, 2, "bundle_range_changed"), (2, 1, "bundle_range_duplicate"),
        ):
            with self.subTest(code=code), patch("apps.data_collectors.collectors.yc.client.build_opener") as opener:
                opener.return_value.open.side_effect = [
                    BytesIO(b'{"state":"000001","data":{"token":"fixture-token"}}'),
                    BytesIO(b'{"state":"000001","data":{"page":1,"prePage":1,"total":2,"list":[{"id":1,"originSku":"SET-A"}]}}'),
                    BytesIO(json.dumps({"state": "000001", "data": {
                        "page": 2, "prePage": 1, "total": total, "list": [{"id": external_id, "originSku": "SET-B"}],
                    }}).encode()),
                ]
                with self.assertRaises(ConnectionServiceError) as result:
                    collect_bundle_date_range(connection_id, end_date=date(2026, 12, 3), page_size=1)
            self.assertEqual(result.exception.code, code)

    def test_collect_bundle_history_splits_ninety_day_window_without_gaps(self):
        """第 91 天进入第二段，两段和各自的分页共用一次网页登录。"""
        connection_id = self.connection.pk
        save_web_account(connection_id, "fixture-user", "fixture-password")
        with patch("apps.data_collectors.collectors.yc.client.build_opener") as opener:
            opener.return_value.open.side_effect = [
                BytesIO(b'{"state":"000001","data":{"token":"fixture-token"}}'),
                BytesIO(b'{"state":"000001","data":{"page":1,"prePage":1,"total":2,"list":[{"id":1,"originSku":"SET-A"}]}}'),
                BytesIO(b'{"state":"000001","data":{"page":2,"prePage":1,"total":2,"list":[{"id":2,"originSku":"SET-B"}]}}'),
                BytesIO(b'{"state":"000001","data":{"page":1,"prePage":1,"total":1,"list":[{"id":3,"originSku":"SET-C"}]}}'),
            ]
            result = collect_bundle_history(connection_id, end_date=date(2026, 12, 9), page_size=1)

        self.assertEqual((result["count"], result["range_count"], result["page_count"]), (3, 2, 3))
        self.assertEqual([row["external_id"] for row in result["results"]], ["1", "2", "3"])
        requests = [call.args[0] for call in opener.return_value.open.call_args_list]
        self.assertEqual(len(requests), 4)
        self.assertTrue(requests[0].full_url.endswith("/api/user/authorization/login"))
        queries = [json.loads(request.data) for request in requests[1:]]
        self.assertEqual([(query["createdAt"], query["page"]) for query in queries], [
            (["2026-09-10 00:00:00", "2026-12-08 23:59:59"], 1),
            (["2026-09-10 00:00:00", "2026-12-08 23:59:59"], 2),
            (["2026-12-09 00:00:00", "2026-12-09 23:59:59"], 1),
        ])
        self.assertTrue(all(request.get_header("Authorization") == "Bearer fixture-token" for request in requests[1:]))
        self.assertFalse(OverseasWarehouseConnection.objects.get(pk=connection_id).bundle_mappings.exists())

    def test_collect_bundle_history_rejects_duplicate_or_failed_second_range(self):
        """不同日期段不能重复报同一记录，后段出错时也不能返回前段数据。"""
        connection_id = self.connection.pk
        save_web_account(connection_id, "fixture-user", "fixture-password")
        duplicate = b'{"state":"000001","data":{"page":1,"prePage":1,"total":1,"list":[{"id":1,"originSku":"SET-A"}]}}'
        for response, error_code in (
            (duplicate, "bundle_history_duplicate"), (b'{"state":"000429"}', "web_bundle_rate_limited"),
        ):
            with self.subTest(error_code=error_code), patch("apps.data_collectors.collectors.yc.client.build_opener") as opener:
                opener.return_value.open.side_effect = [
                    BytesIO(b'{"state":"000001","data":{"token":"fixture-token"}}'),
                    BytesIO(duplicate),
                    BytesIO(response),
                ]
                with self.assertRaises(ConnectionServiceError) as raised:
                    collect_bundle_history(connection_id, end_date=date(2026, 12, 9), page_size=1)
            self.assertEqual(raised.exception.code, error_code)
