"""
-*- coding: utf-8 -*-
@File  : test_03_connection_api.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 验证连接接口、权限和凭据脱敏
"""

import json
import os
from base64 import b64decode
from datetime import date
from io import BytesIO
from unittest.mock import patch

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from django.core.management import call_command
from django.db import connection
from django.db.models.deletion import ProtectedError
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from apps.audit.models import OperationLog
from apps.data_collectors.models import WebCredential
from apps.data_collectors.services.bundle_collection_service import (
    collect_bundle_date_range,
    collect_bundle_history,
    collect_bundle_page,
)
from apps.data_collectors.services.web_account_service import read_web_account, save_web_account
from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.models import OverseasWarehouseConnection
from apps.overseas_warehouse.services.connection_service import read_credentials
from apps.overseas_warehouse.services.credential_crypto import encrypt_credentials
from apps.rbac.models import Permission, Role
from apps.users.models import User
from apps.users.services.token_service import create_access_token


URL = "/api/overseas-warehouse/connections/"
KEY_SETTING = "OVERSEAS_WAREHOUSE_CREDENTIAL_KEY"
APP_KEY = "unique-test-app-key"
APP_SECRET = "unique-test-app-secret"
WEB_ACCOUNT_ACTION = "overseas_warehouse_connections.save_web_account"
WEB_ACCOUNT_TEST_ACTION = "overseas_warehouse_connections.test_web_account"
BUNDLE_SYNC_ACTION = "overseas_warehouse_connections.sync_bundles"


class ConnectionAPITests(TestCase):
    @classmethod
    def setUpTestData(cls):
        """初始化项目权限，准备根管理员和不同权限的普通账号。"""
        call_command("init_rbac_permissions")
        cls.root = User.objects.create(username="warehouse-root", status=User.Status.ACTIVE, is_root=True)
        for code, permissions in (
            ("warehouse_viewer", ["overseas_warehouse.view"]),
            ("warehouse_manager", ["overseas_warehouse.view", "overseas_warehouse.manage_connections"]),
            ("warehouse_other", []),
        ):
            role = Role.objects.create(name=code, code=code)
            role.permissions.add(*Permission.objects.filter(code__in=permissions))
            User.objects.create(username=code, role=role, status=User.Status.ACTIVE)

    def setUp(self):
        """为每个测试设置临时主密钥，并默认以根管理员登录。"""
        self.enterContext(patch.dict(os.environ, {KEY_SETTING: Fernet.generate_key().decode()}))
        self.client = APIClient()
        self.authenticate(self.root)

    def authenticate(self, user):
        """用指定账号的真实 JWT 调用接口，走项目自己的鉴权流程。"""
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {create_access_token(user)}")

    def create(self, **fields):
        """提交一组默认假凭据，可覆盖字段来测试校验失败。"""
        return self.client.post(URL, {
            "name": "元仓主账号", "provider_code": "yc",
            "app_key": APP_KEY, "app_secret": APP_SECRET, **fields,
        }, format="json")

    def assert_safe(self, value, *extra):
        """检查响应或日志里有没有出现测试用的凭据和密文。"""
        content = json.dumps(value, ensure_ascii=False, default=str)
        for secret in (APP_KEY, APP_SECRET, *extra):
            self.assertNotIn(secret, content)

    def test_viewer_can_open_disabled_connection_detail_without_loading_ciphertext(self):
        """只读账号可打开停用连接，详情只查普通配置，也不新增操作日志。"""
        created = self.create(is_active=False)
        self.assertEqual(created.status_code, 201)
        row = OverseasWarehouseConnection.objects.get()
        self.authenticate(User.objects.get(username="warehouse_viewer"))

        with patch.dict(os.environ, {KEY_SETTING: ""}), CaptureQueriesContext(connection) as queries:
            response = self.client.get(f"{URL}{row.pk}/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"], {**created.json()["data"], "web_account_configured": False})
        self.assertFalse(response.json()["data"]["is_active"])
        self.assertTrue(response.json()["data"]["credentials_configured"])
        self.assertTrue(any("overseas_warehouse_connection" in item["sql"] for item in queries))
        self.assertFalse(any("credential_ciphertext" in item["sql"] for item in queries))
        self.assert_safe(response.json(), row.credential_ciphertext)
        self.assertEqual(OperationLog.objects.count(), 1)

    def test_list_and_detail_show_web_account_status_without_reading_credentials(self):
        """普通查看账号能区分两种配置状态，列表一次查出且无需主密钥。"""
        api_only = self.create(name="仅开放平台").json()["data"]["id"]
        both = self.create(name="开放平台和网页").json()["data"]["id"]
        web_username = "unique-test-web-user"
        web_password = "unique-test-web-password"
        web_ciphertext = encrypt_credentials({"username": web_username, "password": web_password})
        WebCredential.objects.create(
            connection_id=both, credential_ciphertext=web_ciphertext, credentials_configured_at=timezone.now(),
        )
        self.authenticate(User.objects.get(username="warehouse_viewer"))

        with patch.dict(os.environ, {KEY_SETTING: ""}):
            with CaptureQueriesContext(connection) as queries:
                listed = self.client.get(URL)
            # 后续两个请求会重置查询记录，先留出列表这次的 SQL。
            list_queries = list(queries)
            api_detail = self.client.get(f"{URL}{api_only}/")
            both_detail = self.client.get(f"{URL}{both}/")

        for response in (listed, api_detail, both_detail):
            self.assertEqual(response.status_code, 200)
            self.assert_safe(response.json(), web_username, web_password, web_ciphertext)
        rows = listed.json()["data"]["results"]
        statuses = {row["id"]: (row["credentials_configured"], row["web_account_configured"]) for row in rows}
        self.assertEqual(statuses, {api_only: (True, False), both: (True, True)})
        self.assertEqual(api_detail.json()["data"], next(row for row in rows if row["id"] == api_only))
        self.assertEqual(both_detail.json()["data"], next(row for row in rows if row["id"] == both))
        self.assertEqual(sum("data_collectors_web_credential" in item["sql"] for item in list_queries), 1)
        self.assertFalse(any("credential_ciphertext" in item["sql"] for item in list_queries))

    def test_connection_detail_requires_view_permission_and_returns_not_found(self):
        """未登录或无查看权限时拦住详情，已授权但记录不存在时返回 404。"""
        self.assertEqual(self.create().status_code, 201)
        row = OverseasWarehouseConnection.objects.get()
        self.client.credentials()
        self.assertEqual(self.client.get(f"{URL}{row.pk}/").status_code, 401)
        self.authenticate(User.objects.get(username="warehouse_other"))
        self.assertEqual(self.client.get(f"{URL}{row.pk}/").status_code, 403)
        self.authenticate(User.objects.get(username="warehouse_viewer"))
        missing = self.client.get(f"{URL}999/")
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(missing.json()["errors"]["code"], "connection_not_found")

    def test_save_and_replace_web_account_only_changes_the_selected_connection(self):
        """连接管理员可以保存和替换网页凭据，响应和日志都只含安全字段。"""
        self.authenticate(User.objects.get(username="warehouse_manager"))
        first = self.create().json()["data"]["id"]
        second = self.create(name="备用连接").json()["data"]["id"]
        url = f"{URL}{first}/web-account/"
        username, password = "fixture-web-user", " fixture-web-pass "

        saved = self.client.put(url, {"username": f" {username} ", "password": password}, format="json")
        self.assertEqual(saved.status_code, 200)
        record = WebCredential.objects.get(connection_id=first)
        self.assertEqual(read_web_account(first), (username, password))
        self.assertEqual(saved.json()["data"], {
            "web_account_configured": True, "configured_at": timezone.localtime(record.credentials_configured_at).isoformat(),
        })
        self.assertNotIn(username, record.credential_ciphertext)
        self.assertNotIn(password, record.credential_ciphertext)
        original_ciphertext = record.credential_ciphertext

        new_password = "fixture-replaced-password"
        replaced = self.client.put(url, {"username": username, "password": new_password}, format="json")
        self.assertEqual(replaced.status_code, 200)
        record.refresh_from_db()
        self.assertNotEqual(record.credential_ciphertext, original_ciphertext)
        self.assertEqual(read_web_account(first), (username, new_password))
        self.assertEqual(WebCredential.objects.count(), 1)
        self.assertTrue(self.client.get(f"{URL}{first}/").json()["data"]["web_account_configured"])
        self.assertFalse(self.client.get(f"{URL}{second}/").json()["data"]["web_account_configured"])

        logs = list(OperationLog.objects.filter(action=WEB_ACCOUNT_ACTION).values())
        self.assertEqual(len(logs), 2)
        self.assertTrue(all(log["changes"] == {"web_account_configured": True} for log in logs))
        self.assert_safe(
            [saved.json(), replaced.json(), logs], username, password, new_password,
            original_ciphertext, record.credential_ciphertext,
        )

    def test_web_account_save_denial_invalid_input_and_key_failure_do_not_disclose_credentials(self):
        """只读用户、无效请求和缺主密钥均无法保存，错误与审计不回显内容。"""
        connection_id = self.create().json()["data"]["id"]
        url = f"{URL}{connection_id}/web-account/"
        username, password = "invalid-fixture-user", "invalid-fixture-password"
        payload = {"username": username, "password": password}
        self.authenticate(User.objects.get(username="warehouse_viewer"))
        denied = self.client.put(url, payload, format="json")
        self.assertEqual(denied.status_code, 403)
        self.authenticate(self.root)
        invalid = self.client.put(url, {"username": username}, format="json")
        unexpected = self.client.put(url, {**payload, password: True}, format="json")
        malformed = self.client.put(url, b'{"password":', content_type="application/json")
        self.assertEqual((invalid.status_code, unexpected.status_code, malformed.status_code), (400, 400, 400))
        with patch.dict(os.environ, {KEY_SETTING: ""}):
            failed = self.client.put(url, payload, format="json")
        self.assertEqual(failed.status_code, 503)
        self.assertEqual(failed.json()["errors"]["code"], "credential_key_invalid")
        self.assertFalse(WebCredential.objects.exists())
        logs = list(OperationLog.objects.filter(action=WEB_ACCOUNT_ACTION).values())
        self.assertEqual(len(logs), 4)
        self.assert_safe(
            [denied.json(), invalid.json(), unexpected.json(), malformed.json(), failed.json(), logs], username, password,
        )

    def test_web_account_save_rolls_back_when_success_log_fails(self):
        """成功日志没能写入时，网页凭据也必须回滚。"""
        connection_id = self.create().json()["data"]["id"]
        with patch("apps.overseas_warehouse.api.views.web_account.create_operation_log", side_effect=RuntimeError):
            response = self.client.put(f"{URL}{connection_id}/web-account/", {
                "username": "rollback-fixture-user", "password": "rollback-fixture-pass",
            }, format="json")
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json()["errors"]["code"], "web_account_save_failed")
        self.assertFalse(WebCredential.objects.exists())

    def test_web_account_login_uses_saved_credentials_and_does_not_return_token(self):
        """只发一次真实格式的网页登录请求，响应和操作日志不含凭据或 Token。"""
        self.authenticate(User.objects.get(username="warehouse_manager"))
        connection_id = self.create().json()["data"]["id"]
        username, password, token = "fixture-login-user", " fixture-login-pass ", "fixture-web-token"
        save_web_account(connection_id, username, password)
        private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        public_key = private_key.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        client_module = "apps.data_collectors.collectors.yc.client"
        supplier_body = json.dumps({"state": "000001", "data": {"token": token}}).encode()
        with (
            patch(f"{client_module}.LOGIN_PUBLIC_KEY", public_key),
            patch(f"{client_module}.time_ns", return_value=1_234_000_000),
            patch(f"{client_module}.build_opener") as opener,
        ):
            opener.return_value.open.return_value = BytesIO(supplier_body)
            response = self.client.post(f"{URL}{connection_id}/web-account/test/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.json()["data"]), {"status", "tested_at"})
        self.assertEqual(response.json()["data"]["status"], "success")
        opener.return_value.open.assert_called_once()
        request = opener.return_value.open.call_args.args[0]
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.full_url, "https://yc-client.anestcang.com/api/user/authorization/login")
        body = json.loads(request.data)
        self.assertEqual(list(body), ["username", "password", "deviceName"])
        self.assertEqual(body["username"], username)
        self.assertEqual(private_key.decrypt(b64decode(body["password"]), padding.PKCS1v15()).decode(), password)
        self.assertEqual(
            private_key.decrypt(b64decode(request.get_header("Sign")), padding.PKCS1v15()).decode(),
            "username|password|deviceName|_t&1234",
        )
        logs = list(OperationLog.objects.filter(action=WEB_ACCOUNT_TEST_ACTION).values())
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0]["result"], OperationLog.Result.SUCCESS)
        self.assert_safe([response.json(), logs], username, password, token)

    def test_web_account_login_checks_access_and_handles_safe_failures(self):
        """未配置、无权限和供应商响应错误都返回固定提示。"""
        connection_id = self.create().json()["data"]["id"]
        url = f"{URL}{connection_id}/web-account/test/"
        secret = "supplier-must-not-echo-this"
        with patch("apps.data_collectors.collectors.yc.client.build_opener") as opener:
            self.authenticate(User.objects.get(username="warehouse_viewer"))
            self.assertEqual(self.client.post(url).status_code, 403)
            self.authenticate(self.root)
            supplied = self.client.post(url, {"password": secret}, format="json")
            missing = self.client.post(url)
            self.assertEqual(supplied.json()["errors"]["code"], "web_account_test_body_not_allowed")
            self.assertEqual(missing.status_code, 400)
            self.assertEqual(missing.json()["errors"]["code"], "web_account_not_configured")
            opener.assert_not_called()

            username, password = "reject-fixture-user", "reject-fixture-password"
            save_web_account(connection_id, username, password)
            for payload, expected_status, expected_code in (
                ({"state": "000002", "msg": secret}, 400, "web_login_rejected"),
                ({"state": "000001", "data": {}}, 502, "web_login_invalid_response"),
                ({"state": "000429", "msg": secret}, 429, "web_login_rate_limited"),
            ):
                with self.subTest(expected_code=expected_code):
                    opener.return_value.open.return_value = BytesIO(json.dumps(payload).encode())
                    response = self.client.post(url)
                    self.assertEqual(response.status_code, expected_status)
                    self.assertEqual(response.json()["errors"]["code"], expected_code)
                    self.assert_safe(response.json(), username, password, secret)
            opener.return_value.open.side_effect = TimeoutError
            self.assertEqual(self.client.post(url).status_code, 504)
        logs = list(OperationLog.objects.filter(action=WEB_ACCOUNT_TEST_ACTION).values())
        self.assert_safe([supplied.json(), logs], username, password, secret)

    def test_web_account_login_rejects_result_if_credentials_changed(self):
        """登录期间替换网页账号时，旧账号登录成功也不能当作当前结果。"""
        connection_id = self.create().json()["data"]["id"]
        save_web_account(connection_id, "fixture-user", "fixture-password")

        def login_while_account_changes(_username, _password):
            """模拟元仓响应前，当前连接的网页账号已被替换。"""
            save_web_account(connection_id, "new-fixture-user", "new-fixture-password")
            return "stale-fixture-token"

        with patch(
            "apps.data_collectors.services.web_account_service.login_yc", side_effect=login_while_account_changes,
        ):
            response = self.client.post(f"{URL}{connection_id}/web-account/test/")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["errors"]["code"], "connection_changed")
        self.assert_safe(response.json(), "stale-fixture-token")

    def test_collect_bundle_page_reads_one_page_without_saving_bundles(self):
        """一条连接登录一次，读一页组合并合并重复子件，组合表保持原样。"""
        connection_id = self.create().json()["data"]["id"]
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
        connection_id = self.create().json()["data"]["id"]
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
        connection_id = self.create().json()["data"]["id"]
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
        connection_id = self.create().json()["data"]["id"]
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
        connection_id = self.create().json()["data"]["id"]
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
        connection_id = self.create().json()["data"]["id"]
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

    def test_bundle_sync_api_imports_once_and_returns_safe_counts(self):
        """空请求使用配置范围，重复同步保持一条组合，响应与日志只返回数量。"""
        self.authenticate(User.objects.get(username="warehouse_manager"))
        connection_id = self.create().json()["data"]["id"]
        username, password = "fixture-bundle-user", "fixture-bundle-password"
        save_web_account(connection_id, username, password)
        payload = {"count": 1, "range_count": 1, "page_count": 1, "results": [{
            "external_id": "123", "bundle_sku": "SET-SYNC-123", "name": "测试组合",
            "required_quantities": {"A": 2},
            "source_created_at": "2026-09-10 10:00:00", "source_updated_at": "2026-12-03 10:00:00",
        }]}
        url = f"{URL}{connection_id}/bundles/sync/"
        with (
            patch("apps.overseas_warehouse.api.views.bundle_sync.timezone.localdate", return_value=date(2026, 12, 3)),
            patch("apps.data_collectors.services.bundle_sync_service.collect_bundle_history", return_value=payload) as collect,
        ):
            first = self.client.post(url)
            second = self.client.post(url)
        self.assertEqual((first.status_code, second.status_code), (200, 200))
        self.assertEqual(first.json()["data"], {
            "count": 1, "range_count": 1, "page_count": 1, "created_count": 1,
            "updated_count": 0, "unchanged_count": 0,
        })
        self.assertEqual(second.json()["data"]["created_count"], 0)
        self.assertEqual(second.json()["data"]["unchanged_count"], 1)
        self.assertEqual(collect.call_count, 2)
        collect.assert_called_with(connection_id, start_date=None, end_date=date(2026, 12, 3), page_size=20)
        saved = OverseasWarehouseConnection.objects.get(pk=connection_id).bundle_mappings.get()
        self.assertEqual(dict(saved.items.values_list("customer_sku", "required_quantity")), {"A": 2})
        logs = list(OperationLog.objects.filter(action=BUNDLE_SYNC_ACTION).order_by("id").values())
        self.assertEqual([log["changes"] for log in logs], [first.json()["data"], second.json()["data"]])
        self.assert_safe([first.json(), second.json(), logs], username, password, "SET-SYNC-123")

    def test_bundle_sync_api_rejects_request_body_and_non_manager(self):
        """有请求体、未配置账号或权限不足时，不发往元仓。"""
        connection_id = self.create().json()["data"]["id"]
        url = f"{URL}{connection_id}/bundles/sync/"
        with patch("apps.data_collectors.services.bundle_sync_service.collect_bundle_history") as collect:
            with_body = self.client.post(url, {"password": "fixture-body-secret"}, format="json")
            self.assertEqual(with_body.status_code, 400)
            self.assertEqual(with_body.json()["errors"]["code"], "bundle_sync_body_not_allowed")
            missing = self.client.post(url)
            self.assertEqual(missing.status_code, 400)
            self.assertEqual(missing.json()["errors"]["code"], "web_account_not_configured")
            self.authenticate(User.objects.get(username="warehouse_viewer"))
            self.assertEqual(self.client.post(url).status_code, 403)
        collect.assert_not_called()
        logs = list(OperationLog.objects.filter(action=BUNDLE_SYNC_ACTION).values())
        self.assert_safe([with_body.json(), logs], "fixture-body-secret")

    def test_bundle_sync_api_rolls_back_if_success_audit_fails(self):
        """同步资料已写入但成功日志落库失败时，组合也回滚。"""
        connection_id = self.create().json()["data"]["id"]
        save_web_account(connection_id, "fixture-bundle-user", "fixture-bundle-password")
        with (
            patch("apps.data_collectors.services.bundle_sync_service.collect_bundle_history", return_value={
                "count": 1, "range_count": 1, "page_count": 1, "results": [{
                    "external_id": "123", "bundle_sku": "SET-123", "name": "", "required_quantities": {"A": 2},
                }],
            }),
            patch("apps.data_collectors.services.bundle_sync_service.create_operation_log", side_effect=RuntimeError),
        ):
            response = self.client.post(f"{URL}{connection_id}/bundles/sync/")
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json()["errors"]["code"], "bundle_sync_failed")
        self.assertFalse(OverseasWarehouseConnection.objects.get(pk=connection_id).bundle_mappings.exists())

    def test_create_list_and_edit_without_disclosing_credentials(self):
        """走一遍正常管理流程，并检查 SQL、响应和审计的脱敏边界。"""
        self.authenticate(User.objects.get(username="warehouse_manager"))
        created = self.create()
        self.assertEqual(created.status_code, 201)
        row = OverseasWarehouseConnection.objects.get()
        ciphertext = row.credential_ciphertext
        self.assertEqual(read_credentials(row).app_secret, APP_SECRET)
        self.assertEqual(set(created.json()["data"]), {
            "id", "name", "provider_code", "is_active", "credentials_configured", "created_at", "updated_at",
        })
        with patch.dict(os.environ, {KEY_SETTING: ""}), CaptureQueriesContext(connection) as queries:
            listed = self.client.get(URL, {"page_size": 1})
        self.assertEqual(listed.status_code, 200)
        self.assertTrue(listed.json()["data"]["results"][0]["credentials_configured"])
        self.assertTrue(any("overseas_warehouse_connection" in item["sql"] for item in queries))
        self.assertFalse(any("credential_ciphertext" in item["sql"] for item in queries))

        url = f"{URL}{row.pk}/"
        renamed = self.client.patch(url, {"name": "新名称", "app_key": "", "app_secret": ""}, format="json")
        self.assertEqual(renamed.status_code, 200)
        row.refresh_from_db()
        self.assertEqual(row.credential_ciphertext, ciphertext)
        replaced = self.client.patch(url, {
            "app_key": "new-test-key", "app_secret": "new-test-secret",
        }, format="json")
        self.assertEqual(replaced.status_code, 200)
        row.refresh_from_db()
        self.assertEqual(read_credentials(row).app_secret, "new-test-secret")
        for response in (created, listed, renamed, replaced):
            self.assert_safe(response.json(), ciphertext, row.credential_ciphertext, "new-test-secret")
        logs = list(OperationLog.objects.filter(module="overseas_warehouse").order_by("id").values())
        self.assertEqual(len(logs), 3)
        self.assertEqual(logs[0]["summary"], "新增了海外仓连接【元仓主账号】")
        self.assertEqual(logs[1]["changes"], {"name": {"before": "元仓主账号", "after": "新名称"}})
        self.assertEqual(logs[2]["changes"], {"credentials_replaced": True})
        self.assert_safe(logs, ciphertext, row.credential_ciphertext, "new-test-secret")

    def test_permission_boundaries_and_denial_audit(self):
        """检查匿名、无权和只读账号的访问结果，以及写入被拒时的记录。"""
        self.client.credentials()
        self.assertEqual(self.client.get(URL).status_code, 401)
        self.authenticate(User.objects.get(username="warehouse_other"))
        self.assertEqual(self.client.get(URL).status_code, 403)
        self.authenticate(User.objects.get(username="warehouse_viewer"))
        self.assertEqual(self.client.get(URL).status_code, 200)
        self.assertEqual(self.create().status_code, 403)
        denied = self.client.patch(f"{URL}123/", {"app_secret": APP_SECRET}, format="json")
        self.assertEqual(denied.status_code, 403)
        log = OperationLog.objects.get(target_id="123")
        self.assertEqual(log.failure_code, "rbac_permission_denied")
        self.assertEqual(log.target_type, "overseas_warehouse_connection")
        self.assert_safe(log.changes)
        self.assertFalse(OverseasWarehouseConnection.objects.exists())

    def test_validation_and_service_failures_are_safe(self):
        """用坏参数、坏 JSON 和缺少主密钥的请求验证错误脱敏。"""
        invalid = self.create(provider_code=APP_SECRET)
        self.assertEqual(invalid.status_code, 400)
        malformed = self.client.post(URL, b'{"app_secret": "\xff"}', content_type="application/json")
        self.assertEqual(malformed.status_code, 400)
        self.assertEqual(self.create().status_code, 201)
        row = OverseasWarehouseConnection.objects.get()
        url = f"{URL}{row.pk}/"
        bad_patch = self.client.patch(url, {"provider_code": APP_SECRET}, format="json")
        pair_missing = self.client.patch(url, {"app_key": APP_KEY}, format="json")
        self.assertEqual(bad_patch.status_code, 400)
        self.assertEqual(pair_missing.status_code, 400)
        self.assertIn("app_secret", pair_missing.json()["errors"])
        with patch.dict(os.environ, {KEY_SETTING: ""}):
            unavailable = self.create(name="另一账号")
        self.assertEqual(unavailable.status_code, 503)
        self.assertEqual(OverseasWarehouseConnection.objects.count(), 1)
        for response in (invalid, malformed, bad_patch, pair_missing, unavailable):
            self.assert_safe(response.json(), row.credential_ciphertext)
        failures = list(OperationLog.objects.filter(module="overseas_warehouse", result="failed").values())
        self.assertEqual(len(failures), 5)
        self.assert_safe(failures, row.credential_ciphertext)

    def test_save_rolls_back_if_success_audit_fails(self):
        """模拟审计写入出错，确认连接不会单独保存成功。"""
        with patch(
            "apps.overseas_warehouse.services.connection_service.create_operation_log",
            side_effect=RuntimeError(APP_SECRET),
        ), self.assertLogs("apps.overseas_warehouse", level="ERROR") as logs:
            response = self.create()
        self.assertEqual(response.status_code, 500)
        self.assertFalse(OverseasWarehouseConnection.objects.exists())
        self.assert_safe(response.json())
        self.assert_safe(logs.output)

    def test_manager_can_delete_without_decrypting_credentials(self):
        """管理账号能删除本地连接，主密钥缺失时也能清理记录。"""
        self.authenticate(User.objects.get(username="warehouse_manager"))
        self.assertEqual(self.create().status_code, 201)
        row = OverseasWarehouseConnection.objects.get()
        with patch.dict(os.environ, {KEY_SETTING: ""}):
            response = self.client.delete(f"{URL}{row.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"], {"deleted_connection_id": row.pk})
        self.assertFalse(OverseasWarehouseConnection.objects.filter(pk=row.pk).exists())
        log = OperationLog.objects.filter(action="overseas_warehouse_connections.delete").values().get()
        self.assertEqual(log["target_id"], str(row.pk))
        self.assertEqual(log["summary"], "删除了海外仓连接【元仓主账号】")
        self.assert_safe([response.json(), log], row.credential_ciphertext)

    def test_delete_unknown_connection_records_safe_failure(self):
        """连接找不到时返回 404，日志只用路径编号记录尝试删除。"""
        response = self.client.delete(f"{URL}999/")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["errors"]["code"], "connection_not_found")
        log = OperationLog.objects.get(action="overseas_warehouse_connections.delete")
        self.assertEqual((log.target_id, log.result, log.failure_code), ("999", "failed", "connection_not_found"))

    def test_viewer_cannot_delete_connection(self):
        """只读账号没有删除权限，连接保持原样并留下越权日志。"""
        self.assertEqual(self.create().status_code, 201)
        row = OverseasWarehouseConnection.objects.get()
        self.authenticate(User.objects.get(username="warehouse_viewer"))
        response = self.client.delete(f"{URL}{row.pk}/")
        self.assertEqual(response.status_code, 403)
        self.assertTrue(OverseasWarehouseConnection.objects.filter(pk=row.pk).exists())
        log = OperationLog.objects.get(failure_code="rbac_permission_denied")
        self.assertEqual(log.target_id, str(row.pk))
        self.assert_safe([response.json(), log.changes], row.credential_ciphertext)

    def test_delete_protected_connection_reports_existing_reference(self):
        """模拟其他业务保护连接时，接口提示先处理相关配置。"""
        self.assertEqual(self.create().status_code, 201)
        row = OverseasWarehouseConnection.objects.get()
        with patch.object(
            OverseasWarehouseConnection, "delete", side_effect=ProtectedError(APP_SECRET, [row]),
        ):
            response = self.client.delete(f"{URL}{row.pk}/")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["errors"]["code"], "connection_in_use")
        self.assertEqual(response.json()["message"], "该连接仍被其他业务使用，请先处理相关配置。")
        self.assertTrue(OverseasWarehouseConnection.objects.filter(pk=row.pk).exists())
        failure = OperationLog.objects.filter(failure_code="connection_in_use").values().get()
        self.assert_safe([response.json(), failure], row.credential_ciphertext)

    def test_delete_rolls_back_if_success_audit_fails(self):
        """模拟成功日志写不进去，确认记录和密文都能回滚。"""
        self.assertEqual(self.create().status_code, 201)
        row = OverseasWarehouseConnection.objects.get()
        with patch(
            "apps.overseas_warehouse.services.connection_service.create_operation_log",
            side_effect=RuntimeError(APP_SECRET),
        ), self.assertLogs("apps.overseas_warehouse", level="ERROR") as logs:
            response = self.client.delete(f"{URL}{row.pk}/")
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json()["errors"]["code"], "connection_delete_failed")
        restored = OverseasWarehouseConnection.objects.get(pk=row.pk)
        self.assertEqual(restored.credential_ciphertext, row.credential_ciphertext)
        failure = OperationLog.objects.filter(failure_code="connection_delete_failed").values().get()
        self.assert_safe([response.json(), logs.output, failure], row.credential_ciphertext)
