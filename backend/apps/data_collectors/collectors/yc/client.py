"""
-*- coding: utf-8 -*-
@File  : client.py
@Author: 61ackPink
@Time  : 2026/12/02
@Desc  : 发送元仓网页登录和组合读取请求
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
    LOGIN_HEADERS,
    LOGIN_PUBLIC_KEY,
    config,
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

    device_name = config["public_config"]["device_name"]
    payload = {"username": username, "password": encrypted_password, "deviceName": device_name}
    request = _build_request(config["login_config"]["url"], payload, key, LOGIN_HEADERS["Authorization"])
    response = _read_web_response(request, error_prefix="web_login", operation="登录")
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


def read_bundle_mapping_response(payload: dict, token: str) -> dict:
    """
    使用已有网页登录会话读取元仓的一页组合。

    Args:
        payload: 按元仓字段顺序构造的组合查询参数。
        token: 本次采集使用的网页会话 Token。

    Returns:
        元仓组合列表响应，供采集函数核对分页并转换记录。
    """
    key = load_pem_public_key(LOGIN_PUBLIC_KEY)
    request = _build_request(config["bundle_config"]["url"], payload, key, f"Bearer {token}")
    response = _read_web_response(request, error_prefix="web_bundle", operation="组合读取")
    if response.get("state") == "000429":
        raise ConnectionServiceError("web_bundle_rate_limited", "元仓组合读取请求过于频繁，请稍后再试。")
    if response.get("state") != "000001":
        raise ConnectionServiceError("web_bundle_rejected", "元仓未能返回组合清单，请检查网页账号权限。")
    return response


def _build_request(url, payload, key, authorization):
    """
    按网页登录和业务请求共用的规则生成请求头及请求体。

    Args:
        url: 配置里固定的元仓地址。
        payload: 要按原字段顺序发出的请求体。
        key: 元仓公开的 RSA 公钥。
        authorization: 当前请求使用的网页授权头。

    Returns:
        可以交给 HTTP 客户端发送的 POST 请求。
    """
    timestamp_ms = time_ns() // 1_000_000
    sign = _encrypt_text(key, "|".join([*payload, f"_t&{timestamp_ms}"]))
    headers = {
        **LOGIN_HEADERS,
        "Authorization": authorization,
        "devicename": config["public_config"]["device_name"],
        "sign": sign,
    }
    return Request(
        url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST",
    )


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


def _read_web_response(request: Request, *, error_prefix: str, operation: str) -> dict:
    """
    发送元仓网页请求并解析 JSON。

    Args:
        request: 发往固定元仓地址的请求。
        error_prefix: 用于区分登录和组合读取的错误编码前缀。
        operation: 错误里显示的操作名称。

    Returns:
        响应对象。网络和格式错误统一转成安全提示。
    """
    public_config = config["public_config"]
    timeout = public_config["request_timeout_seconds"]
    max_response_bytes = public_config["max_response_bytes"]
    try:
        with build_opener(NoLoginRedirectHandler()).open(request, timeout=timeout) as response:
            body = response.read(max_response_bytes + 1)
    except HTTPError as error:
        http_status = error.code
        error.close()
        if http_status == 429:
            raise ConnectionServiceError(f"{error_prefix}_rate_limited", f"元仓{operation}请求过于频繁，请稍后再试。") from None
        if http_status in (401, 403):
            message = "元仓网页登录失败，请检查网页账号和密码。" if error_prefix == "web_login" else "元仓网页拒绝读取组合，请检查账号权限。"
            raise ConnectionServiceError(f"{error_prefix}_rejected", message) from None
        raise ConnectionServiceError(f"{error_prefix}_request_failed", f"元仓网页{operation}请求失败，请稍后再试。") from None
    except URLError as error:
        if isinstance(error.reason, TimeoutError):
            raise ConnectionServiceError(f"{error_prefix}_timeout", f"元仓网页{operation}超时，请稍后再试。") from None
        raise ConnectionServiceError(f"{error_prefix}_request_failed", "暂时无法连接元仓网页，请检查网络。") from None
    except TimeoutError:
        raise ConnectionServiceError(f"{error_prefix}_timeout", f"元仓网页{operation}超时，请稍后再试。") from None
    except (OSError, HTTPException):
        raise ConnectionServiceError(f"{error_prefix}_request_failed", "暂时无法连接元仓网页，请检查网络。") from None

    if len(body) > max_response_bytes:
        raise ConnectionServiceError(f"{error_prefix}_invalid_response", f"元仓网页{operation}响应超出允许大小。")
    try:
        result = json.loads(body)
    except (ValueError, RecursionError):
        raise ConnectionServiceError(f"{error_prefix}_invalid_response", f"元仓网页{operation}响应格式不正确。") from None
    if not isinstance(result, dict):
        raise ConnectionServiceError(f"{error_prefix}_invalid_response", f"元仓网页{operation}响应格式不正确。")
    return result
