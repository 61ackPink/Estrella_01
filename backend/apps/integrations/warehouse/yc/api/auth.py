"""
-*- coding: utf-8 -*-
@File  : auth.py
@Author: 61ackPink
@Time : 2026/12/7 11:28
@Desc : 申请和复用 Token：申请token, 复用已有的token, token失效后换新token
"""

from threading import Lock
from time import monotonic

from django.core.cache.backends.locmem import LocMemCache
from django.core.exceptions import ValidationError

from apps.integrations.warehouse.yc.api.client import (
    YcClient,
    YcRequestsError,
)
from apps.integrations.warehouse.yc.config import (
    url_config,
    token_cache_config
)

import logging


# =============== 控制台日志 ===============
logger = logging.getLogger(__name__)


# =============== token缓存配置 ===============
_token_cache = LocMemCache(
    token_cache_config.TOKEN_CACHE_NAME,
    {"MAX_ENTRIES": token_cache_config.TOKEN_CACHE_MAX_ENTRIES},
)
_token_locks = tuple(
    Lock() for _ in range(token_cache_config.TOKEN_CACHE_LOCK_COUNT)
)


def request_token(client: YcClient, *, app_key: str, app_secret: str) -> str:
    """
    向元仓授权接口 获取 token
    Args:
        client: yc client
        app_key: key
        app_secret: secret

    Returns:

    """
    # 1、读取登录地址，按元仓要求组织凭据
    login_url = url_config.api_config["login"]["url"]
    payload = {
        "appKey": app_key,
        "appSecret": app_secret,
    }

    # 2、发起登录请求，请求失败时把异常返回给调用方
    response = client.post(login_url, payload)

    # 3、校验授权响应，返回token
    data = response.get("data")
    if not isinstance(data, dict):
        raise YcRequestsError("yc_invalid_response", "元仓授权响应缺少有效的 data。")

    token = data.get("token")
    token_type = data.get("tokenType")

    if not isinstance(token_type, str) or token_type.lower() != "bearer":
        raise YcRequestsError("yc_invalid_response", "元仓授权响应的 Token 类型不正确。")

    if (
            not isinstance(token, str)
            or not token
            or not all("!" <= char <= "~" for char in token)
    ):
        raise YcRequestsError("yc_invalid_response", "元仓授权响应缺少有效的 Token。")

    return token


def verify_credentials(credentials: dict) -> None:
    """用当前保存的元仓凭据发起一次新的授权。"""
    app_key = credentials.get("app_key")
    app_secret = credentials.get("app_secret")

    if (
        not isinstance(app_key, str)
        or not app_key.strip()
        or not isinstance(app_secret, str)
        or not app_secret.strip()
    ):
        raise ValidationError({"credentials": "已保存的元仓凭据不完整。"})

    request_token(YcClient(), app_key=app_key, app_secret=app_secret)


def get_token(client: YcClient, *, connection_id: int, credential_version: str, app_key: str, app_secret: str) -> str:
    """
    获取token
        若缓存token可用，直接返回
        不可用，调用request_token获取新token
    Args:
        client: yc client
        connection_id: 连接id
        credential_version:
        app_key: app_key
        app_secret: app_secret

    Returns:

    """
    """复用当前连接和凭据版本的 Token，必要时向元仓申请。"""
    # 1、按连接和凭据版本区分缓存。同一个键在进程内使用同一把锁
    cache_key = f"{connection_id}:{credential_version}"
    lock = _token_locks[hash(cache_key) % len(_token_locks)]

    with lock:
        # 2、缓存仍在复用窗口内，直接返回
        cached_entry  = _token_cache.get(cache_key)
        if cached_entry is not None:
            cached_token, received_at = cached_entry
            if monotonic() - received_at < token_cache_config.TOKEN_REUSE_SECONDS:
                logger.debug("复用元仓 Token，连接 ID=%s", connection_id)
                return cached_token

        # 3. 重新授权。元仓返回同一个 Token 时，保留首次收到的时间。
        token = request_token(client, app_key=app_key, app_secret=app_secret)
        logger.debug("元仓授权成功，连接 ID=%s", connection_id)
        if cached_entry is None or cached_entry[0] != token:
            _token_cache.set(
                cache_key,
                (token, monotonic()),
                timeout=token_cache_config.TOKEN_TRACKING_SECONDS,
            )

        return token



if __name__ == '__main__':
    app_key = "yc_anV6uQl8WiuiVt1lAfiJBCOim"
    app_secret = "HE36cu0YntY1mVTiYuRK5VUvxM8O"
    token = request_token(YcClient(), app_key=app_key, app_secret=app_secret)
    print(token)
