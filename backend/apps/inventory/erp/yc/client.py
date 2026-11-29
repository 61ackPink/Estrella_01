"""
-*- coding: utf-8 -*-
@File  : client.py
@Author: 61ackPink
@Time  : 2026/11/28
@Desc  : 负责元仓登录、HTTP 请求和安全错误处理
"""

import json
from decimal import Decimal
from http.client import HTTPException
from threading import Lock
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from django.core.cache.backends.locmem import LocMemCache

from apps.inventory.erp.errors import ERPConnectionError


LOGIN_PATH = "/api/openPlatform/authorization/login"
WAREHOUSE_PATH = "/api/openPlatform/baseData/customerWarehouse"
STOCK_PATH = "/api/openPlatform/stock/list"
PRODUCT_LIST_PATH = "/api/openPlatform/product/list"
PRODUCT_DETAIL_PATH = "/api/openPlatform/product/detail"
REQUEST_TIMEOUT = 15
MAX_RESPONSE_BYTES = 1024 * 1024
LOGIN_CACHE_SECONDS = 60 * 60

# 登录凭证只放在当前后端进程的内存里，按账号配置隔开。
_LOGIN_CACHE = LocMemCache("inventory-yuancang-login", {"TIMEOUT": LOGIN_CACHE_SECONDS, "MAX_ENTRIES": 256})
_LOGIN_LOCKS = tuple(Lock() for _ in range(32))


def invalid_response():
    return ERPConnectionError("erp_invalid_response", "元仓返回的数据格式不符合预期。")


class NoRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # 跳转地址可能属于别的网站，带账号资料的请求直接停止。
        return None


class YuanCangClient:
    def __init__(self, config):
        self.config = config
        self.opener = build_opener(NoRedirectHandler())
        self._login_key = config.account_fingerprint
        self._login_lock = _LOGIN_LOCKS[int(self._login_key[:8], 16) % len(_LOGIN_LOCKS)]

    def post_authenticated(self, path, data, *, timeout=REQUEST_TIMEOUT, verify_credentials=False):
        """业务请求共用登录凭证。元仓说凭证失效时，只重新登录并重试一次。"""
        authorization = self._get_authorization(verify_credentials=verify_credentials)
        response = self._post(path, data, authorization=authorization, timeout=timeout)
        if response.get("state") == "000401":
            authorization = self._get_authorization(rejected=authorization)
            response = self._post(path, data, authorization=authorization, timeout=timeout)
            if response.get("state") == "000401":
                # 重试后仍然失效，下次查询从登录开始。别删掉其他请求刚换好的凭证。
                with self._login_lock:
                    if _LOGIN_CACHE.get(self._login_key) == authorization:
                        _LOGIN_CACHE.delete(self._login_key)
        return response

    def _get_authorization(self, *, rejected=None, verify_credentials=False):
        cached = _LOGIN_CACHE.get(self._login_key)
        if cached is not None and cached != rejected and not verify_credentials:
            return cached
        with self._login_lock:
            # 同账号同时查库存时，等前一个请求登录完，直接用它拿到的凭证。
            cached = _LOGIN_CACHE.get(self._login_key)
            if cached is not None and cached != rejected and not verify_credentials:
                return cached
            _LOGIN_CACHE.delete(self._login_key)
            authorization = self._login()
            _LOGIN_CACHE.set(self._login_key, authorization)
            return authorization

    def _login(self):
        login = self._post(LOGIN_PATH, {"appKey": self.config.app_key, "appSecret": self.config.app_secret})
        if login.get("state") != "000001":
            raise ERPConnectionError("erp_authentication_failed", "元仓登录失败，请核对账号凭据。")

        data = login.get("data")
        if not isinstance(data, dict):
            raise invalid_response()
        token = data.get("token")
        token_type = data.get("tokenType")
        if not all(self._valid_header_part(value) for value in (token_type, token)):
            raise invalid_response()
        return f"{token_type} {token}"

    @staticmethod
    def _valid_header_part(value):
        return isinstance(value, str) and bool(value) and all("!" <= char <= "~" for char in value)

    def _post(self, path, data, *, authorization=None, timeout=REQUEST_TIMEOUT):
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if authorization:
            headers["Authorization"] = authorization
        try:
            request = Request(
                self.config.base_url + path, data=json.dumps(data).encode("utf-8"),
                headers=headers, method="POST",
            )
            with self.opener.open(request, timeout=timeout) as response:
                body = response.read(MAX_RESPONSE_BYTES + 1)
        except HTTPError as exc:
            exc.close()
            if exc.code in (401, 403):
                if authorization:
                    # 有的响应直接用 HTTP 状态，按同一种方式处理权限错误。
                    return {"state": "000401" if exc.code == 401 else "000403"}
                raise ERPConnectionError(
                    "erp_authentication_failed", "元仓登录失败，请核对账号凭据。",
                ) from None
            raise ERPConnectionError("erp_request_failed", "元仓接口请求失败。") from None
        except TimeoutError:
            raise ERPConnectionError("erp_timeout", "元仓接口请求超时。", status_code=504) from None
        except URLError as exc:
            if isinstance(exc.reason, TimeoutError):
                raise ERPConnectionError("erp_timeout", "元仓接口请求超时。", status_code=504) from None
            raise ERPConnectionError("erp_unreachable", "暂时无法连接元仓接口。") from None
        except (OSError, ValueError, HTTPException):
            raise ERPConnectionError("erp_unreachable", "暂时无法连接元仓接口。") from None

        if len(body) > MAX_RESPONSE_BYTES:
            raise invalid_response()
        try:
            result = json.loads(body, parse_float=Decimal)
        except (ValueError, RecursionError):
            raise invalid_response() from None
        if not isinstance(result, dict):
            raise invalid_response()
        return result
