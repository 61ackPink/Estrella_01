"""
-*- coding: utf-8 -*-
@File  : client.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 发送元仓请求并缓存各连接的授权 Token
"""

import json
from decimal import Decimal
from dataclasses import dataclass
from http.client import HTTPException
from threading import Lock
from time import monotonic
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from django.core.cache.backends.locmem import LocMemCache

from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.providers.yc.api.endpoints import LOGIN_PATH, PRODUCT_DETAIL_PATH, STOCK_PATH
from apps.overseas_warehouse.providers.yc.config.http import (
    BASE_URL,
    MAX_RESPONSE_BYTES,
    REQUEST_TIMEOUT_SECONDS,
    TOKEN_REUSE_SECONDS,
    TOKEN_TRACKING_SECONDS,
)


@dataclass(frozen=True, repr=False)
class TokenEntry:
    """记录 Token 和首次收到它的时间，便于判断还能复用多久。"""

    token: str
    received_at: float


_TOKEN_CACHE = LocMemCache("overseas-warehouse-yc-tokens", {"MAX_ENTRIES": 256})
_TOKEN_LOCKS = tuple(Lock() for _ in range(32))


class NoRedirectHandler(HTTPRedirectHandler):
    """拦住跳转，避免请求头或凭据被带到其他地址。"""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        """让跳转由请求层当成失败处理。"""
        return None


class YuanCangClient:
    """用交给自己的凭据请求元仓，按连接和凭据版本隔离授权缓存。"""

    def __init__(self, credentials, cache_key):
        """保存本次要用的凭据，并选出同一连接并发授权时共用的锁。"""
        self._credentials = credentials
        self._cache_key = cache_key
        self._lock = _TOKEN_LOCKS[hash(cache_key) % len(_TOKEN_LOCKS)]
        self._opener = build_opener(NoRedirectHandler())

    def authorize(self, *, verify_credentials=False):
        """获取可用 Token。手动测试时向元仓再次验证当前保存的凭据。"""
        return self._get_token(force=verify_credentials)

    def post_authenticated(self, path, payload):
        """发起业务请求。鉴权失效时最多重新授权和重试各一次。"""
        token = self._get_token()
        try:
            return self._post(path, payload, token=token)
        except ConnectionServiceError as exc:
            if exc.code != "yc_token_rejected":
                raise

        try:
            replacement = self._get_token(rejected=token)
        except ConnectionServiceError:
            self._discard_token(token)
            raise
        # 元仓短时间内可能返回同一个 Token。重复使用已被拒绝的值没有意义。
        if replacement == token:
            self._discard_token(token)
            raise ConnectionServiceError("yc_token_rejected", "元仓返回的授权已失效，请稍后重试。")
        try:
            return self._post(path, payload, token=replacement)
        except ConnectionServiceError as exc:
            if exc.code == "yc_token_rejected":
                self._discard_token(replacement)
            raise

    def _get_token(self, *, force=False, rejected=None):
        """同一凭据并发请求时复用已取到的 Token，避免每个请求都去授权。"""
        with self._lock:
            entry = _TOKEN_CACHE.get(self._cache_key)
            if (
                not force and entry is not None and entry.token != rejected
                and monotonic() - entry.received_at < TOKEN_REUSE_SECONDS
            ):
                return entry.token

            response = self._post(LOGIN_PATH, {
                "appKey": self._credentials.app_key,
                "appSecret": self._credentials.app_secret,
            })
            data = response.get("data")
            token = data.get("token") if isinstance(data, dict) else None
            token_type = data.get("tokenType") if isinstance(data, dict) else None
            if (
                not isinstance(token_type, str) or token_type.lower() != "bearer"
                or not isinstance(token, str) or not token
                or not all("!" <= char <= "~" for char in token)
            ):
                raise ConnectionServiceError("yc_invalid_response", "元仓授权响应格式不正确。")

            # 20 分钟内重新授权可能得到相同 Token，沿用它第一次被看到的时间。
            if entry is None or entry.token != token:
                _TOKEN_CACHE.set(self._cache_key, TokenEntry(token, monotonic()), TOKEN_TRACKING_SECONDS)
            return token

    def _discard_token(self, token):
        """删掉仍在缓存里的失效 Token，保留其他请求刚取到的新值。"""
        with self._lock:
            entry = _TOKEN_CACHE.get(self._cache_key)
            if entry is not None and entry.token == token:
                _TOKEN_CACHE.delete(self._cache_key)

    def _post(self, path, payload, *, token=None):
        """发出带超时的 HTTPS 请求，并将元仓错误换成固定提示。"""
        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        request = Request(
            BASE_URL + path, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST",
        )
        try:
            with self._opener.open(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
                body = response.read(MAX_RESPONSE_BYTES + 1)
        except HTTPError as exc:
            error_status = exc.code
            exc.close()
            if error_status in (400, 401, 403, 422, 429):
                raise _request_error(f"{error_status:06d}", path=path, authorized=bool(token)) from None
            raise ConnectionServiceError("yc_request_failed", "元仓接口暂时无法完成请求。") from None
        except TimeoutError:
            raise ConnectionServiceError("yc_timeout", "请求元仓超时，请稍后重试。") from None
        except URLError as exc:
            if isinstance(exc.reason, TimeoutError):
                raise ConnectionServiceError("yc_timeout", "请求元仓超时，请稍后重试。") from None
            raise ConnectionServiceError("yc_unreachable", "暂时无法连接元仓，请检查网络。") from None
        except (OSError, HTTPException):
            raise ConnectionServiceError("yc_unreachable", "暂时无法连接元仓，请检查网络。") from None

        if len(body) > MAX_RESPONSE_BYTES:
            raise ConnectionServiceError("yc_invalid_response", "元仓响应超出允许大小。")
        try:
            # 库存数量可能有小数，解析时保留原始精度，避免先经过浮点数。
            result = json.loads(body, parse_float=Decimal if path == STOCK_PATH else float)
        except (ValueError, RecursionError):
            raise ConnectionServiceError("yc_invalid_response", "元仓响应格式不正确。") from None
        if not isinstance(result, dict) or not isinstance(result.get("state"), str):
            raise ConnectionServiceError("yc_invalid_response", "元仓响应格式不正确。")
        if result["state"] != "000001":
            raise _request_error(result["state"], path=path, authorized=bool(token))
        return result


def _request_error(state, *, path, authorized):
    """识别鉴权、权限和限流问题，元仓原始消息不传给调用方。"""
    if state == "000429":
        return ConnectionServiceError("yc_rate_limited", "元仓请求过于频繁，请稍后重试。")
    if not authorized and state in ("000400", "000401", "000403", "000422"):
        return ConnectionServiceError("yc_authorization_failed", "元仓授权失败，请检查连接凭据。")
    if authorized and state == "000401":
        return ConnectionServiceError("yc_token_rejected", "元仓授权已失效，请稍后重试。")
    # 013002 是实测的商品不存在状态，只在商品详情接口上解释为找不到商品。
    if authorized and path == PRODUCT_DETAIL_PATH and state == "013002":
        return ConnectionServiceError("product_not_found", "当前海外仓账号下未找到该商品。")
    if authorized and state == "000403":
        if path == STOCK_PATH:
            return ConnectionServiceError("yc_stock_forbidden", "元仓账号没有读取库存的权限。")
        if path == PRODUCT_DETAIL_PATH:
            return ConnectionServiceError("yc_product_detail_forbidden", "元仓账号没有读取商品详情的权限。")
        return ConnectionServiceError("yc_warehouse_forbidden", "元仓账号没有读取客户仓库的权限。")
    return ConnectionServiceError("yc_request_failed", "元仓接口暂时无法完成请求。")
