"""
-*- coding: utf-8 -*-
@File  : yuancang.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 连接元仓开放平台并读取仓库和库存
"""

import json
import os
from decimal import Decimal, InvalidOperation
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from apps.inventory.erp.errors import ERPConnectionError
from apps.inventory.erp.stock import StockRecord


LOGIN_PATH = "/api/openPlatform/authorization/login"
WAREHOUSE_PATH = "/api/openPlatform/baseData/customerWarehouse"
STOCK_PATH = "/api/openPlatform/stock/list"
MAX_STOCK_PAGE_SIZE = 100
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

    def _login(self):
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
        return f"{token_type} {token}"

    def check_connection(self):
        # 每次都重新登录，确保测到的是当前填好的凭据。
        response = self._post(WAREHOUSE_PATH, {}, authorization=self._login())
        if response.get("state") != "000001":
            if response.get("state") == "000401":
                raise ERPConnectionError("erp_warehouse_access_denied", "元仓拒绝读取仓库，请检查账号权限。")
            raise ERPConnectionError("erp_warehouse_query_failed", "元仓仓库查询失败。")

        warehouses = response.get("data")
        if not isinstance(warehouses, list) or not all(isinstance(item, dict) for item in warehouses):
            raise self._invalid_response()
        # 空列表也是成功，只表示这个账号目前没有可用仓库。
        return len(warehouses)

    def read_stock_page(
        self, *, warehouse_code: str, external_skus: list[str],
        page: int = 1, page_size: int = MAX_STOCK_PAGE_SIZE,
    ) -> tuple[StockRecord, ...]:
        """按一个仓库和一组已知 SKU 读取一页，按元仓返回顺序保留记录。"""
        if (
            not isinstance(warehouse_code, str) or not warehouse_code.strip()
            or type(page) is not int or page < 1
            or type(page_size) is not int or not 1 <= page_size <= MAX_STOCK_PAGE_SIZE
            or not isinstance(external_skus, (list, tuple))
            or not 1 <= len(external_skus) <= MAX_STOCK_PAGE_SIZE
            or any(not isinstance(sku, str) or not sku.strip() for sku in external_skus)
        ):
            raise ValueError("请提供仓库编码、1 到 100 个 SKU 和有效分页参数。")

        skus = list(dict.fromkeys(sku.strip() for sku in external_skus))
        warehouse_code = warehouse_code.strip()
        payload = {
            "warehouseCode": warehouse_code,
            "customerSku": skus,
            "page": page,
            "prePage": page_size,
        }
        response = self._post(STOCK_PATH, payload, authorization=self._login())
        if response.get("state") == "000401":
            # 元仓说登录凭证失效时，再登录试一次，避免一直重复查。
            response = self._post(STOCK_PATH, payload, authorization=self._login())
        if response.get("state") == "000401":
            raise ERPConnectionError("erp_stock_access_denied", "元仓拒绝读取库存，请检查账号权限。")
        if response.get("state") != "000001":
            raise ERPConnectionError("erp_stock_query_failed", "元仓库存查询失败。")

        data = response.get("data")
        items = data.get("list") if isinstance(data, dict) else None
        if not isinstance(items, list):
            raise self._invalid_response()
        expected_skus = set(skus)
        # 留下元仓返回的每一行，方便后续核对同一 SKU 的多条库存。
        return tuple(self._stock_record(item, warehouse_code, expected_skus) for item in items)

    def _stock_record(self, item, warehouse_code, expected_skus):
        if not isinstance(item, dict):
            raise self._invalid_response()
        sku = item.get("customerSku")
        returned_warehouse = item.get("warehouseCode")
        site_code = item.get("siteCode")
        if (
            not isinstance(sku, str) or sku not in expected_skus
            or (returned_warehouse is not None and returned_warehouse != warehouse_code)
            or (site_code is not None and not isinstance(site_code, str))
        ):
            raise self._invalid_response()
        return StockRecord(
            warehouse_code=warehouse_code,
            site_code=site_code,
            external_sku=sku,
            total=self._quantity(item.get("inventory")),
            available=self._quantity(item.get("available")),
            waiting_for_shelf=self._quantity(item.get("waitShelf")),
            # 备货和调拨的实际含义要跟元仓确认，先分开留着。
            preparing=self._quantity(item.get("prepare")),
            transferring=self._quantity(item.get("transfer")),
        )

    def _quantity(self, value):
        if value is None:
            return None
        if isinstance(value, bool) or not isinstance(value, (str, int, Decimal)):
            raise self._invalid_response()
        try:
            quantity = Decimal(value)
        except InvalidOperation:
            raise self._invalid_response() from None
        if not quantity.is_finite():
            raise self._invalid_response()
        return quantity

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
                if path == STOCK_PATH:
                    raise ERPConnectionError(
                        "erp_stock_access_denied", "元仓拒绝读取库存，请检查账号权限。",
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
            raise self._invalid_response()
        try:
            result = json.loads(body, parse_float=Decimal)
        except (ValueError, RecursionError):
            raise self._invalid_response() from None
        if not isinstance(result, dict):
            raise self._invalid_response()
        return result
