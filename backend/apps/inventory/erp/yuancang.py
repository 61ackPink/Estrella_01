"""
-*- coding: utf-8 -*-
@File  : yuancang.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 连接元仓开放平台并查询账号能访问的仓库
"""

import json
import os
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from apps.inventory.erp.errors import ERPConnectionError


LOGIN_PATH = "/api/openPlatform/authorization/login"
WAREHOUSE_PATH = "/api/openPlatform/baseData/customerWarehouse"
REQUEST_TIMEOUT = 15
MAX_RESPONSE_BYTES = 1024 * 1024


class NoRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # 跳转地址可能属于别的网站，带账号资料的请求直接停止。
        return None


class YuanCangAdapter:
    """只跟元仓打交道，库存页面不需要认识元仓的字段和错误码。"""

    def __init__(self, credential_profile):
        # default 沿用旧项目的变量名。多个账号各用一组带名字的变量。
        prefix = "YUANCANG" if credential_profile == "default" else f"YUANCANG_{credential_profile.upper()}"
        self.base_url = os.getenv(f"{prefix}_API_BASE_URL", "").strip().rstrip("/")
        self.app_key = os.getenv(f"{prefix}_APP_KEY", "").strip()
        self.app_secret = os.getenv(f"{prefix}_APP_SECRET", "").strip()

        try:
            url = urlsplit(self.base_url)
            valid_url = (
                url.scheme == "https" and url.hostname
                and (url.port is None or 1 <= url.port <= 65535)
                and url.username is None and url.password is None
                and not (url.query or url.fragment)
            )
        except ValueError:
            valid_url = False
        if not valid_url or not self.app_key or not self.app_secret:
            raise ERPConnectionError(
                "erp_configuration_missing", "元仓部署配置缺失或地址无效，请检查对应环境变量。",
                status_code=503,
            )
        self.opener = build_opener(NoRedirectHandler())

    def check_connection(self):
        # 每次都重新登录，确保测到的是当前填好的凭据。
        login = self._post(LOGIN_PATH, {"appKey": self.app_key, "appSecret": self.app_secret})
        if login.get("state") != "000001":
            raise ERPConnectionError("erp_authentication_failed", "元仓登录失败，请核对账号凭据。")

        data = login.get("data")
        if not isinstance(data, dict):
            raise self._invalid_response()
        token = data.get("token")
        token_type = data.get("tokenType")
        if not all(self._valid_header_part(value) for value in (token_type, token)):
            raise self._invalid_response()

        response = self._post(WAREHOUSE_PATH, {}, authorization=f"{token_type} {token}")
        if response.get("state") != "000001":
            if response.get("state") == "000401":
                raise ERPConnectionError("erp_warehouse_access_denied", "元仓拒绝读取仓库，请检查账号权限。")
            raise ERPConnectionError("erp_warehouse_query_failed", "元仓仓库查询失败。")

        warehouses = response.get("data")
        if not isinstance(warehouses, list) or not all(isinstance(item, dict) for item in warehouses):
            raise self._invalid_response()
        # 空列表也是成功，只表示这个账号目前没有可用仓库。
        return len(warehouses)

    @staticmethod
    def _valid_header_part(value):
        return isinstance(value, str) and bool(value) and all("!" <= char <= "~" for char in value)

    @staticmethod
    def _invalid_response():
        return ERPConnectionError("erp_invalid_response", "元仓返回的数据格式不符合预期。")

    def _post(self, path, data, *, authorization=None):
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if authorization:
            headers["Authorization"] = authorization
        try:
            request = Request(
                self.base_url + path, data=json.dumps(data).encode("utf-8"),
                headers=headers, method="POST",
            )
            with self.opener.open(request, timeout=REQUEST_TIMEOUT) as response:
                body = response.read(MAX_RESPONSE_BYTES + 1)
        except HTTPError as exc:
            exc.close()
            if exc.code in (401, 403):
                if authorization:
                    raise ERPConnectionError(
                        "erp_warehouse_access_denied", "元仓拒绝读取仓库，请检查账号权限。",
                    ) from None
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
            raise self._invalid_response()
        try:
            result = json.loads(body)
        except (ValueError, RecursionError):
            raise self._invalid_response() from None
        if not isinstance(result, dict):
            raise self._invalid_response()
        return result
