"""
-*- coding: utf-8 -*-
@File  : client.py
@Author: 61ackPink
@Time : 2026/12/7 11:37
@Desc  : 构造元仓开放 API 请求头，处理授权和业务状态
"""

import logging
from urllib.parse import urlsplit

from common.logging.timer import timer
from apps.integrations.warehouse.yc.config import http_config, url_config
from apps.integrations.warehouse.yc.common.http import YcRequestsError, post_json


logger = logging.getLogger(__name__)


class YcClient:
    """发送元仓开放 API 请求。"""

    def __init__(self):
        self.base_url = urlsplit(url_config.pub_config["api_base_url"]["url"])

    def post(self, url, payload, *, token=None):
        """发送开放 API 请求，授权登录时无需传入 Token。"""

        # 1. 构造本次请求的 API 请求头。
        headers = {"Accept": "application/json"}
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"

        # 2. 交给元仓公共请求函数发送并解析响应。
        result = post_json(url, payload, base_url=self.base_url, headers=headers)

        # 3. 按开放 API 的规则检查业务状态。
        if not isinstance(result.get("state"), str):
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
