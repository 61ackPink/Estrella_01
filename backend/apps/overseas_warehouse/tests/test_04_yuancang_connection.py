"""
-*- coding: utf-8 -*-
@File  : test_04_yuancang_connection.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 模拟元仓接口，验证连接测试、授权复用和脱敏
"""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from io import BytesIO
from threading import Barrier
from unittest.mock import patch

from cryptography.fernet import Fernet
from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient

from apps.audit.models import OperationLog
from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.models import DisabledWarehouse
from apps.overseas_warehouse.providers.yc.api.client import YuanCangClient, _TOKEN_CACHE
from apps.overseas_warehouse.providers.yc.api.endpoints import CUSTOMER_WAREHOUSES_PATH, LOGIN_PATH
from apps.overseas_warehouse.providers.yc.config.http import BASE_URL, TOKEN_REUSE_SECONDS
from apps.overseas_warehouse.services.connection_service import YuanCangCredentials, create_connection
from apps.overseas_warehouse.tests.warehouse_fixtures import seed_synced_warehouses
from apps.rbac.models import Permission, Role
from apps.users.models import User
from apps.users.services.token_service import create_access_token


APP_KEY = "example-app-key-never-log"
APP_SECRET = "example-app-secret-never-log"
TOKEN = "example-token-never-log"
WAREHOUSE = "example-private-warehouse"
TRANSPORT = "apps.overseas_warehouse.providers.yc.api.client.build_opener"
CLOCK = "apps.overseas_warehouse.providers.yc.api.client.monotonic"


@contextmanager
def supplier_response(payload):
    """提供一个与 HTTP 客户端读取方式相同的模拟响应。"""
    with BytesIO(json.dumps(payload).encode("utf-8")) as response:
        yield response


def authorization(token=TOKEN):
    """返回含指定 Token 的元仓授权成功响应。"""
    return supplier_response({"state": "000001", "data": {"token": token, "tokenType": "Bearer"}})


def warehouses():
    """返回带可识别的假仓库数据，便于确认内容没有泄露。"""
    return supplier_response({"state": "000001", "data": [{"code": "001", "name": WAREHOUSE}]})


class YuanCangClientTests(SimpleTestCase):
    """验证日常请求的 Token 复用和失效重试。"""

    def setUp(self):
        """隔离内存缓存，并用模拟传输来统计授权次数。"""
        _TOKEN_CACHE.clear()
        self.addCleanup(_TOKEN_CACHE.clear)
        opener = self.enterContext(patch(TRANSPORT)).return_value
        self.open = opener.open
        self.credentials = YuanCangCredentials(APP_KEY, APP_SECRET)

    def test_reuses_token_per_credentials_version(self):
        """同一版本跨客户端复用 Token，换密后必须重新授权。"""
        self.open.side_effect = [authorization(), warehouses(), warehouses(), authorization("new-token"), warehouses()]
        YuanCangClient(self.credentials, "one:old").post_authenticated(CUSTOMER_WAREHOUSES_PATH, {})
        YuanCangClient(self.credentials, "one:old").post_authenticated(CUSTOMER_WAREHOUSES_PATH, {})
        YuanCangClient(self.credentials, "one:new").post_authenticated(CUSTOMER_WAREHOUSES_PATH, {})
        self.assertEqual(
            [call.args[0].full_url for call in self.open.call_args_list],
            [BASE_URL + path for path in (LOGIN_PATH, CUSTOMER_WAREHOUSES_PATH,
                                         CUSTOMER_WAREHOUSES_PATH, LOGIN_PATH, CUSTOMER_WAREHOUSES_PATH)],
        )

    def test_same_token_keeps_original_reuse_deadline(self):
        """手动测试拿到同一个 Token 时，原来的缓存有效时间不会往后延。"""
        self.open.side_effect = [authorization(), authorization(), authorization("new-token")]
        client = YuanCangClient(self.credentials, "same")
        with patch(CLOCK, return_value=100):
            self.assertEqual(client.authorize(), TOKEN)
        with patch(CLOCK, return_value=200):
            self.assertEqual(client.authorize(verify_credentials=True), TOKEN)
            self.assertEqual(client.authorize(), TOKEN)
            self.assertEqual(self.open.call_count, 2)
        with patch(CLOCK, return_value=100 + TOKEN_REUSE_SECONDS):
            self.assertEqual(client.authorize(), "new-token")
        self.assertEqual(self.open.call_count, 3)

    def test_concurrent_requests_only_authorize_once(self):
        """两个请求同时缺少 Token 时，只让其中一个去元仓授权。"""
        ready = Barrier(2, timeout=2)
        self.open.side_effect = [authorization()]

        def authorize():
            """让两个调用都准备好后，再同时请求同一连接的 Token。"""
            ready.wait()
            return YuanCangClient(self.credentials, "concurrent").authorize()

        with ThreadPoolExecutor(max_workers=2) as executor:
            requests = [executor.submit(authorize) for _ in range(2)]
            self.assertEqual([item.result(timeout=3) for item in requests], [TOKEN, TOKEN])
        self.open.assert_called_once()

    def test_retries_once_using_new_token(self):
        """元仓拒绝原 Token 时，重新授权取得新值并重试一次。"""
        self.open.side_effect = [
            authorization(), supplier_response({"state": "000401"}), authorization("new-token"), warehouses(),
        ]
        YuanCangClient(self.credentials, "refresh").post_authenticated(CUSTOMER_WAREHOUSES_PATH, {})
        self.assertEqual(self.open.call_count, 4)
        self.assertEqual(self.open.call_args.args[0].get_header("Authorization"), "Bearer new-token")

    def test_stops_if_supplier_returns_same_rejected_token(self):
        """重复收到已被拒绝的 Token 时停止，避免多发一次无用的仓库请求。"""
        self.open.side_effect = [authorization(), supplier_response({"state": "000401"}), authorization()]
        with self.assertRaises(ConnectionServiceError) as error:
            YuanCangClient(self.credentials, "rejected").post_authenticated(CUSTOMER_WAREHOUSES_PATH, {})
        self.assertEqual(error.exception.code, "yc_token_rejected")
        self.assertEqual(self.open.call_count, 3)


class ConnectionTestAPITests(TestCase):
    """通过真实 JWT 和模拟元仓 HTTP 响应验证测试连接 API。"""

    def setUp(self):
        """准备已保存的加密连接和拥有管理权限的根管理员。"""
        _TOKEN_CACHE.clear()
        self.addCleanup(_TOKEN_CACHE.clear)
        self.enterContext(patch.dict(os.environ, {"OVERSEAS_WAREHOUSE_CREDENTIAL_KEY": Fernet.generate_key().decode()}))
        self.connection = create_connection(
            provider_code="yc", name="测试账号", app_key=APP_KEY, app_secret=APP_SECRET,
        )
        self.url = f"/api/overseas-warehouse/connections/{self.connection.pk}/test/"
        self.client = APIClient()
        self.root = User.objects.create(username="warehouse-root", is_root=True, status=User.Status.ACTIVE)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {create_access_token(self.root)}")
        self.open = self.enterContext(patch(TRANSPORT)).return_value.open

    def assert_safe(self, response):
        """检查接口响应和操作日志是否包含任何测试凭据、Token 或仓库数据。"""
        logs = list(OperationLog.objects.values("changes", "failure_message", "summary"))
        combined = json.dumps([response.json(), logs], ensure_ascii=False)
        for value in (APP_KEY, APP_SECRET, TOKEN, WAREHOUSE, self.connection.credential_ciphertext):
            self.assertNotIn(value, combined)

    def test_success_uses_saved_credentials_and_returns_only_status_and_time(self):
        """确认测试读取已保存的凭据、手动测试每次授权，并记录安全耗时。"""
        self.open.side_effect = [authorization(), authorization()]
        for _ in range(2):
            response = self.client.post(self.url)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["data"]["status"], "success")
            self.assertEqual(set(response.json()["data"]), {"status", "tested_at"})
            self.assert_safe(response)
        self.assertEqual(self.open.call_count, 2)
        for call in self.open.call_args_list:
            login = call.args[0]
            self.assertTrue(login.full_url.endswith(LOGIN_PATH))
            self.assertEqual(json.loads(login.data), {"appKey": APP_KEY, "appSecret": APP_SECRET})
        log = OperationLog.objects.order_by("-id").first()
        self.assertEqual(log.action, "overseas_warehouse_connections.test")
        self.assertEqual(log.summary, "测试了海外仓连接【测试账号】")
        self.assertEqual(set(log.changes), {"authorization_ms", "test_duration_ms"})

    def test_authorization_failure_timeout_and_invalid_token_are_safe(self):
        """分别验证凭据错误、授权超时和收到无效 Token 时的安全错误。"""
        cases = (
            ([supplier_response({"state": "000400", "msg": APP_SECRET})], 502, "yc_authorization_failed"),
            ([TimeoutError(APP_SECRET)], 504, "yc_timeout"),
            ([supplier_response({"state": "000001", "data": {"tokenType": "Bearer"}})], 502, "yc_invalid_response"),
        )
        for calls, status, code in cases:
            with self.subTest(code=code):
                self.open.side_effect = calls
                response = self.client.post(self.url)
                self.assertEqual(response.status_code, status)
                self.assertEqual(response.json()["errors"]["code"], code)
                self.assertTrue(OperationLog.objects.filter(result="failed", failure_code=code).exists())
                self.assert_safe(response)

    def test_rejects_body_disabled_connection_and_unauthorized_user_before_calling_supplier(self):
        """拒绝临时传入凭据、停用连接或越权测试，且不发出网络请求。"""
        rejected = self.client.post(self.url, {"app_secret": APP_SECRET}, format="json")
        self.assertEqual(rejected.status_code, 400)
        self.assert_safe(rejected)
        other = User.objects.create(username="warehouse-viewer", status=User.Status.ACTIVE)
        token = create_access_token(other)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        denied = self.client.post(self.url)
        self.assertEqual(denied.status_code, 403)
        self.assertTrue(OperationLog.objects.filter(failure_code="rbac_permission_denied").exists())
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {create_access_token(self.root)}")
        self.connection.is_active = False
        self.connection.save(update_fields=["is_active"])
        inactive = self.client.post(self.url)
        self.assertEqual(inactive.status_code, 400)
        self.assertEqual(inactive.json()["errors"]["code"], "connection_inactive")
        self.open.assert_not_called()

    def test_connection_changed_during_request_does_not_report_success(self):
        """测试期间停用连接时，旧请求的成功结果不能当成当前结果。"""
        def authorize_after_disabling(*args, **kwargs):
            """让连接在授权请求返回前被停用。"""
            self.disable_during_request()
            return authorization()

        self.open.side_effect = authorize_after_disabling
        response = self.client.post(self.url)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["errors"]["code"], "connection_changed")
        self.assertFalse(OperationLog.objects.filter(result="success").exists())

    def disable_during_request(self, *args, **kwargs):
        """模拟等服务商响应时，有人在配置页停用了连接。"""
        self.connection.is_active = False
        self.connection.save(update_fields=["is_active"])
        return {"data": []}

    def test_config_warehouse_lookup_reads_synced_rows_without_erp(self):
        """先同步一次，之后反复打开仓库 Tab 都读本地普通资料。"""
        def warehouse_response():
            """准备包含额外资料的元仓响应，确认只返回配置页需要的字段。"""
            return supplier_response({"state": "000001", "data": [
                {"code": "055", "name": " 示例仓 ", "siteCode": "TH", "contacts": APP_SECRET},
                {"code": "007", "name": "", "address": TOKEN},
            ]})

        self.open.side_effect = [authorization(), warehouse_response()]
        url = self.url.replace("/test/", "/warehouses/")
        synced = self.client.post(f"{url}sync/")
        self.assertEqual(synced.status_code, 200)
        for _ in range(2):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["data"], {"synced_at": synced.json()["data"]["synced_at"], "warehouses": [
                {"warehouse_code": "007", "name": None, "site_code": None, "is_active": True},
                {"warehouse_code": "055", "name": "示例仓", "site_code": "TH", "is_active": True},
            ]})
            self.assert_safe(response)
        self.assertEqual(self.open.call_count, 2)
        self.assertEqual(OperationLog.objects.count(), 1)

    def test_empty_warehouse_list_is_distinct_from_supplier_failure(self):
        """未同步和同步为空分别显示，清单异常时保留上次同步时间。"""
        url = self.url.replace("/test/", "/warehouses/")
        self.assertEqual(self.client.get(url).json()["data"], {"warehouses": [], "synced_at": None})
        self.open.side_effect = [
            authorization(),
            supplier_response({"state": "000001", "data": []}),
            supplier_response({"state": "000001", "data": [{"code": "ABC"}, {"code": "abc"}]}),
            supplier_response({"state": "000001", "data": [{"code": "055", "name": 5}]}),
            TimeoutError(APP_SECRET),
        ]
        empty = self.client.post(f"{url}sync/")
        self.assertEqual(empty.status_code, 200)
        synced_empty = {"warehouses": [], "synced_at": empty.json()["data"]["synced_at"]}
        self.assertEqual(self.client.get(url).json()["data"], synced_empty)
        for status_code, error_code in (
            (502, "yc_invalid_response"), (502, "yc_invalid_response"), (504, "yc_timeout"),
        ):
            with self.subTest(error_code=error_code):
                response = self.client.post(f"{url}sync/")
                self.assertEqual(response.status_code, status_code)
                self.assertEqual(response.json()["errors"]["code"], error_code)
                self.assert_safe(response)
                self.assertEqual(self.client.get(url).json()["data"], synced_empty)

    def test_lists_all_account_warehouses_across_sites(self):
        """元仓返回泰国和马来西亚的仓时，两个仓都显示在账号清单中。"""
        seed_synced_warehouses(
            self.connection,
            {"warehouse_code": "055", "name": "泰国仓", "site_code": "TH"},
            {"warehouse_code": "008", "name": "马来仓", "site_code": "MY"},
        )
        url = self.url.replace("/test/", "/warehouses/")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"]["warehouses"], [
            {"warehouse_code": "008", "name": "马来仓", "site_code": "MY", "is_active": True},
            {"warehouse_code": "055", "name": "泰国仓", "site_code": "TH", "is_active": True},
        ])
        self.open.assert_not_called()

    def test_warehouse_status_persists_and_does_not_affect_other_warehouses_or_connections(self):
        """同一账号下两仓独立开关，其他账号下的相同编码也独立。"""
        rows = [
            {"warehouse_code": "055", "name": "泰国仓", "site_code": "TH"},
            {"warehouse_code": "008", "name": "马来仓", "site_code": "MY"},
        ]
        other = create_connection(
            provider_code="yc", name="备用连接", app_key=APP_KEY, app_secret=APP_SECRET,
        )
        url = self.url.replace("/test/", "/warehouses/")
        status_url = f"{url}status/"
        seed_synced_warehouses(self.connection, *rows)
        seed_synced_warehouses(other, *rows)
        for _ in range(2):
            disabled = self.client.patch(status_url, {"warehouse_code": "008", "is_active": False}, format="json")
            self.assertEqual(disabled.status_code, 200)
            self.assertEqual(disabled.json()["data"], {"warehouse_code": "008", "is_active": False})
        self.assertEqual(DisabledWarehouse.objects.get().warehouse_code, "008")
        current = self.client.get(url).json()["data"]["warehouses"]
        self.assertEqual([(row["warehouse_code"], row["is_active"]) for row in current], [
            ("008", False), ("055", True),
        ])
        other_url = f"/api/overseas-warehouse/connections/{other.pk}/warehouses/"
        other_rows = self.client.get(other_url).json()["data"]["warehouses"]
        self.assertEqual(len(other_rows), 2)
        self.assertTrue(all(row["is_active"] for row in other_rows))
        enabled = self.client.patch(status_url, {"warehouse_code": "008", "is_active": True}, format="json")
        self.assertEqual(enabled.status_code, 200)
        self.assertTrue(self.client.get(url).json()["data"]["warehouses"][0]["is_active"])
        self.assertFalse(DisabledWarehouse.objects.exists())
        self.open.assert_not_called()
        self.assertEqual(OperationLog.objects.filter(
            action="overseas_warehouse_warehouses.change_status", result="success",
        ).count(), 2)
        self.assert_safe(enabled)

    def test_warehouse_status_rejects_invalid_unknown_and_unauthorized_changes(self):
        """拒绝错误类型、未开通仓和无权限账号，保护实际仓库设置。"""
        url = self.url.replace("/test/", "/warehouses/status/")
        for payload in ({"warehouse_code": 8, "is_active": False}, {"warehouse_code": "008", "is_active": "false"}):
            self.assertEqual(self.client.patch(url, payload, format="json").status_code, 400)
        self.open.assert_not_called()
        seed_synced_warehouses(self.connection, {"warehouse_code": "001"})
        rejected = self.client.patch(url, {"warehouse_code": "008", "is_active": False}, format="json")
        self.assertEqual(rejected.json()["errors"]["code"], "warehouse_not_available")
        viewer = User.objects.create(username="warehouse-status-viewer", status=User.Status.ACTIVE)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {create_access_token(viewer)}")
        self.assertEqual(self.client.patch(url, {"warehouse_code": "001", "is_active": False}, format="json").status_code, 403)
        self.open.assert_not_called()
        self.assertFalse(DisabledWarehouse.objects.exists())
        self.assert_safe(rejected)

    def test_warehouse_status_rolls_back_if_audit_fails(self):
        """写入审计失败时保持原来的启用状态，并隐藏异常里的内部信息。"""
        seed_synced_warehouses(self.connection, {"warehouse_code": "001"})
        url = self.url.replace("/test/", "/warehouses/status/")
        with patch(
            "apps.overseas_warehouse.services.warehouse_visibility_service.create_operation_log",
            side_effect=RuntimeError(APP_SECRET),
        ), self.assertLogs("apps.overseas_warehouse", level="ERROR") as logs:
            response = self.client.patch(url, {"warehouse_code": "001", "is_active": False}, format="json")
        self.assertEqual(response.status_code, 500)
        self.assertFalse(DisabledWarehouse.objects.exists())
        self.assertNotIn(APP_SECRET, str(logs.output))
        self.assert_safe(response)

    def test_warehouse_setting_does_not_block_connection_deletion(self):
        """删除连接时清理它的仓库开关和本地仓库清单。"""
        seed_synced_warehouses(self.connection, {"warehouse_code": "001"})
        DisabledWarehouse.objects.create(connection=self.connection, warehouse_code="001")
        response = self.client.delete(self.url.removesuffix("test/"))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(DisabledWarehouse.objects.exists())
        self.assertFalse(self.connection.synced_warehouses.exists())

    def test_warehouse_lookup_checks_permission_and_connection_before_contacting_yc(self):
        """只有连接管理员可读取，停用或不存在的连接也不会访问元仓。"""
        url = self.url.replace("/test/", "/warehouses/")
        role = Role.objects.create(name="仓库查看", code="warehouse_viewer")
        role.permissions.add(Permission.objects.create(name="查看连接", code="overseas_warehouse.view"))
        viewer = User.objects.create(username="warehouse-viewer", role=role, status=User.Status.ACTIVE)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {create_access_token(viewer)}")
        self.assertEqual(self.client.get(url).status_code, 403)

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {create_access_token(self.root)}")
        missing = self.client.get("/api/overseas-warehouse/connections/999/warehouses/")
        self.assertEqual(missing.status_code, 404)
        self.connection.is_active = False
        self.connection.save(update_fields=["is_active"])
        inactive = self.client.get(url)
        self.assertEqual(inactive.status_code, 400)
        self.assertEqual(inactive.json()["errors"]["code"], "connection_inactive")
        self.open.assert_not_called()

    def test_warehouse_lookup_rejects_results_when_connection_changes(self):
        """查仓时连接被停用，要提示重查而不是交付过时清单。"""
        url = self.url.replace("/test/", "/warehouses/")
        seed_synced_warehouses(self.connection, {"warehouse_code": "001"})
        with patch("apps.overseas_warehouse.services.warehouse_query_service.list_synced_warehouses") as read:
            read.side_effect = self.disable_during_request
            response = self.client.get(url)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["errors"]["code"], "connection_changed")
