"""
-*- coding: utf-8 -*-
@File  : http.py
@Desc  : 元仓开放 API 和网页接口共用的 HTTP 请求及异常处理
"""

import json
import logging
from urllib.parse import SplitResult, urlsplit

import requests

from common.http.session import get_session
from common.logging.timer import timer
from apps.integrations.warehouse.yc.config import http_config


logger = logging.getLogger(__name__)


class YcRequestsError(Exception):
    """保存请求失败的原因，供调用方区分网络、HTTP 和业务错误。"""

    def __init__(self, code, message, *, http_status=None, provider_state=None):
        super().__init__(message)
        self.code = code
        self.http_status = http_status
        self.provider_state = provider_state


def post_json(url: str, payload: dict,  *, base_url: SplitResult, headers: dict, timeout: int = http_config.REQUEST_TIMEOUT_SECONDS, ) -> dict:
    """
    发送元仓 JSON 请求，返回完整响应字典，由调用方判断业务状态。

    Args:
        url: 当前接口的请求地址。
        payload: 按接口要求组装的请求体。
        base_url: 客户端从配置中解析的固定根地址。
        headers: 当前请求的授权、签名等请求头。
        timeout: 建立连接和读取响应的超时时间，单位为秒。
    """

    # 1. 限制请求目标，避免 API 和网页的授权信息发往错误的域名。
    try:
        target = urlsplit(url)
    except ValueError:
        raise YcRequestsError("yc_invalid_url", "元仓请求地址格式不正确。") from None

    if target.scheme != "https" or not target.netloc or target.netloc != base_url.netloc:
        raise YcRequestsError("yc_invalid_url", "请求地址与元仓配置的域名不符。")

    try:
        # 2. 复用连接池，分块读取响应并限制正文大小。
        with timer(logger, f"元仓 HTTP 请求 {target.path}"):
            with get_session().post(
                    url=url,
                    json=payload,
                    headers=headers,
                    timeout=timeout,
                    allow_redirects=False,
                    stream=True,
            ) as response:
                if not 200 <= response.status_code < 300:
                    raise YcRequestsError(
                        "yc_http_error",
                        "元仓接口请求失败",
                        http_status=response.status_code,
                    )

                body = bytearray()

                for chunk in response.iter_content(chunk_size=64 * 1024):
                    body.extend(chunk)

                    if len(body) > http_config.MAX_RESPONSE_BYTES:
                        raise YcRequestsError("yc_invalid_response", "元仓响应超出允许大小。")
    except requests.Timeout:
        raise YcRequestsError("yc_timeout", "请求元仓超时。") from None
    except requests.RequestException:
        raise YcRequestsError("yc_request_failed", "请求元仓失败。") from None

    try:
        # 3. 解析 JSON，保留原始业务状态和数据。
        with timer(logger, "元仓 JSON 解析"):
            result = json.loads(body)

    except (ValueError, RecursionError):
        raise YcRequestsError("yc_invalid_response", "元仓响应格式不正确。") from None

    if not isinstance(result, dict):
        raise YcRequestsError("yc_invalid_response", "元仓响应格式不正确。")

    return result
