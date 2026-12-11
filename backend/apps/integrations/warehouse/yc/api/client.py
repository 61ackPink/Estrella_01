"""
-*- coding: utf-8 -*-
@File  : client.py
@Author: 61ackPink
@Time : 2026/12/7 11:37
@Desc : 
"""

import json
import requests
import logging

from urllib.parse import urlsplit
from common.logging.timer import timer
from common.http.session import get_session

from apps.integrations.warehouse.yc.config import (
    url_config,
    http_config
)


logger = logging.getLogger(__name__)


class YcRequestsError(Exception):
    """
    保存请求失败的原因，供调用方判断
    """

    def __init__(self, code, message, *, http_status=None, provider_state=None):
        """
        Args:
            code:
            message:
            http_status:
            provider_state:
        """
        super().__init__(message)
        self.code = code
        self.http_status = http_status
        self.provider_state = provider_state


class YcClient():
    """
    发送元仓API请求
    """
    def __init__(self):
        self.base_url = urlsplit(url_config.pub_config["api_base_url"]["url"])
        # SplitResult(scheme='https', netloc='api.yc-client.anestcang.com', path='', query='', fragment='')
        # print(self.base_url)

    def post(self, url, payload, *, token=None):
        """
        JSON POST请求
        Args:
            url: url
            payload: 请求载荷
            token:  token

        Returns:

        """
        target = urlsplit(url)
        if target.scheme != "https" or target.netloc != self.base_url.netloc:
            raise YcRequestsError("yc_invalid_url", "请求地址不属于元仓的API")

        headers = {
            "Accept": "application/json",
        }

        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        try:
            # 获取当前线程的 HTTP 会话，复用已有网络连接
            # 统计发送请求及读取完整响应的耗时。
            with timer(logger, f"元仓 HTTP 请求 {target.path}"):
                with get_session().post(
                        url=url,
                        json=payload,
                        headers=headers,
                        timeout=http_config.REQUEST_TIMEOUT_SECONDS,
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
                            raise YcRequestsError("yc_invalid_response", "元仓响应超出允许大小。", )
        except requests.Timeout:
            raise YcRequestsError("yc_timeout", "请求元仓超时。") from None
        except requests.RequestException:
            raise YcRequestsError("yc_request_failed", "请求元仓失败。") from None

        try:
            # 统计 JSON 数据解析耗时。
            with timer(logger, "元仓 JSON 解析"):
                result = json.loads(body)

        except (ValueError, RecursionError):
            raise YcRequestsError("yc_invalid_response", "元仓响应格式不正确。", ) from None

        if not isinstance(result, dict) or not isinstance(result.get("state"), str):
            raise YcRequestsError("yc_invalid_response", "元仓响应缺少状态字段。")

        if result["state"] != http_config.SUCCESS_STATE:
            raise YcRequestsError(
                "yc_request_failed",
                "元仓未能完成请求。",
                provider_state=result["state"],
            )

        return result

    def auth_post(self, url: str, payload: dict, *, connection_id: int, credential_version: str, credentials: dict,) -> dict:
        """
        获取可用的元仓 Token，再发送 POST 请求
        Args:
            url: url
            payload: 请求载荷
            connection_id:
            credential_version:
            credentials: dict,

        Returns:

        """
        from apps.integrations.warehouse.yc.api.auth import get_token
        # 1. 获取当前连接和凭据版本对应的 Token。
        with timer(logger, "获取元仓 Token"):
            token = get_token(
                self,
                connection_id=connection_id,
                credential_version=credential_version,
                credentials=credentials,
            )
        # 2. 带上 Token 发送请求，返回元仓响应。
        return self.post(url, payload, token=token)


if __name__ == '__main__':
    Yc = YcClient()













