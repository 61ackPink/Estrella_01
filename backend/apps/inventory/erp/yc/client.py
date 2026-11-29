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
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from apps.inventory.erp.errors import ERPConnectionError


LOGIN_PATH = "/api/openPlatform/authorization/login"
WAREHOUSE_PATH = "/api/openPlatform/baseData/customerWarehouse"
STOCK_PATH = "/api/openPlatform/stock/list"
PRODUCT_LIST_PATH = "/api/openPlatform/product/list"
PRODUCT_DETAIL_PATH = "/api/openPlatform/product/detail"
REQUEST_TIMEOUT = 15
MAX_RESPONSE_BYTES = 1024 * 1024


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

    def login(self):
        login = self.post(LOGIN_PATH, {"appKey": self.config.app_key, "appSecret": self.config.app_secret})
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

    def post(self, path, data, *, authorization=None, timeout=REQUEST_TIMEOUT):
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
                if path == STOCK_PATH:
                    raise ERPConnectionError(
                        "erp_stock_access_denied", "元仓拒绝读取库存，请检查账号权限。",
                    ) from None
                if path == PRODUCT_DETAIL_PATH:
                    raise ERPConnectionError(
                        "erp_product_access_denied", "ERP 拒绝读取商品资料，请检查账号权限。",
                    ) from None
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
            raise invalid_response()
        try:
            result = json.loads(body, parse_float=Decimal)
        except (ValueError, RecursionError):
            raise invalid_response() from None
        if not isinstance(result, dict):
            raise invalid_response()
        return result
