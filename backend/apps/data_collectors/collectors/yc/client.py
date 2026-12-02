"""
-*- coding: utf-8 -*-
@File  : client.py
@Author: 61ackPink
@Time  : 2026/12/02
@Desc  : 向元仓发起网页账号登录请求
"""

import json
from base64 import b64encode
from http.client import HTTPException
from time import time_ns
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.serialization import load_pem_public_key

from apps.data_collectors.collectors.yc.config import (
    DEVICE_NAME,
    LOGIN_HEADERS,
    LOGIN_PUBLIC_KEY,
    LOGIN_URL,
    MAX_RESPONSE_BYTES,
    REQUEST_TIMEOUT_SECONDS,
)
from apps.overseas_warehouse.exceptions import ConnectionServiceError


class NoLoginRedirectHandler(HTTPRedirectHandler):
    """固定登录请求的目的地，避免跳转把登录信息带给别的网站。"""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        """
        将跳转交给请求层当作失败处理。

        Returns:
            None，表示这次请求不跟随跳转。
        """
        return None


def login(username: str, password: str) -> str:
    """
    用一套网页账号向元仓发起一次登录。

    Args:
        username: 后端已读取的网页用户名。
        password: 后端已解密的网页密码。

    Returns:
        元仓签发的会话 Token，只供后台使用。
    """
    key = load_pem_public_key(LOGIN_PUBLIC_KEY)
    # 密码先按网页的协议加密。请求体字段顺序还会用来生成请求签名。
    try:
        encrypted_password = _encrypt_text(key, password)
    except ValueError:
        raise ConnectionServiceError("web_login_password_too_long", "网页密码过长，元仓无法接收。") from None

    payload = {"username": username, "password": encrypted_password, "deviceName": DEVICE_NAME}
    timestamp_ms = time_ns() // 1_000_000
    sign = _encrypt_text(key, "|".join([*payload, f"_t&{timestamp_ms}"]))
    request = Request(
        LOGIN_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={**LOGIN_HEADERS, "sign": sign},
        method="POST",
    )

    response = _read_login_response(request)
    state = response.get("state")
    if state == "000429":
        raise ConnectionServiceError("web_login_rate_limited", "元仓登录请求过于频繁，请稍后再试。")
    if not isinstance(state, str) or not state:
        raise ConnectionServiceError("web_login_invalid_response", "元仓网页登录响应不完整。")
    if state != "000001":
        # 元仓错误原文可能带账号信息，只返回统一提示。
        raise ConnectionServiceError("web_login_rejected", "元仓网页登录失败，请检查网页账号和密码。")
    data = response.get("data")
    token = data.get("token") if isinstance(data, dict) else None
    if not isinstance(token, str) or not token or not all("!" <= char <= "~" for char in token):
        raise ConnectionServiceError("web_login_invalid_response", "元仓网页登录响应缺少有效会话。")
    return token


def _encrypt_text(public_key, value: str) -> str:
    """
    按现有元仓网页登录协议加密一段文本。

    Args:
        public_key: 从元仓公开配置读取的 RSA 公钥。
        value: 登录密码或签名原文。

    Returns:
        Base64 编码后的加密内容。
    """
    return b64encode(public_key.encrypt(value.encode("utf-8"), padding.PKCS1v15())).decode("ascii")


def _read_login_response(request: Request) -> dict:
    """
    发送登录请求，解析元仓的 JSON 响应。

    Args:
        request: 发往元仓固定登录地址的请求。

    Returns:
        登录响应对象。网络和格式错误统一转成安全提示。
    """
    try:
        with build_opener(NoLoginRedirectHandler()).open(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            body = response.read(MAX_RESPONSE_BYTES + 1)
    except HTTPError as error:
        http_status = error.code
        error.close()
        if http_status == 429:
            raise ConnectionServiceError("web_login_rate_limited", "元仓登录请求过于频繁，请稍后再试。") from None
        if http_status in (401, 403):
            raise ConnectionServiceError("web_login_rejected", "元仓网页登录失败，请检查网页账号和密码。") from None
        raise ConnectionServiceError("web_login_request_failed", "元仓网页登录请求失败，请稍后再试。") from None
    except URLError as error:
        if isinstance(error.reason, TimeoutError):
            raise ConnectionServiceError("web_login_timeout", "元仓网页登录超时，请稍后再试。") from None
        raise ConnectionServiceError("web_login_request_failed", "暂时无法连接元仓网页，请检查网络。") from None
    except TimeoutError:
        raise ConnectionServiceError("web_login_timeout", "元仓网页登录超时，请稍后再试。") from None
    except (OSError, HTTPException):
        raise ConnectionServiceError("web_login_request_failed", "暂时无法连接元仓网页，请检查网络。") from None

    if len(body) > MAX_RESPONSE_BYTES:
        raise ConnectionServiceError("web_login_invalid_response", "元仓网页登录响应超出允许大小。")
    try:
        result = json.loads(body)
    except (ValueError, RecursionError):
        raise ConnectionServiceError("web_login_invalid_response", "元仓网页登录响应格式不正确。") from None
    if not isinstance(result, dict):
        raise ConnectionServiceError("web_login_invalid_response", "元仓网页登录响应格式不正确。")
    return result
