"""
-*- coding: utf-8 -*-
@File  : test_04_yuancang_connection.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 使用模拟响应验证旧版元仓客户端的授权复用与重试
"""

import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from io import BytesIO
from threading import Barrier
from unittest.mock import patch

from django.test import SimpleTestCase

from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.providers.yc.api.client import YuanCangClient, _TOKEN_CACHE
from apps.overseas_warehouse.providers.yc.api.endpoints import CUSTOMER_WAREHOUSES_PATH, LOGIN_PATH
from apps.overseas_warehouse.providers.yc.config.http import BASE_URL, TOKEN_REUSE_SECONDS
from apps.overseas_warehouse.services.connection_service import YuanCangCredentials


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
