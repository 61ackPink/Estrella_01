"""
-*- coding: utf-8 -*-
@File  : client.py
@Author: 61ackPink
@Time : 2026/12/12 09:42
@Desc : 网页请求
"""

from urllib.parse import urlsplit

from cryptography.hazmat.primitives.serialization import load_pem_public_key
from apps.integrations.warehouse.yc.common.http import post_json
from apps.integrations.warehouse.yc.config import url_config, web_config
from apps.integrations.warehouse.yc.web.crypto import generate_sign


def _build_headers(payload: dict, authorization: str) -> dict:
    """根据待发送的请求体和授权信息组装元仓网页请求头。"""

    # 1. 加载元仓网页公钥，按请求体的字段顺序生成签名。
    public_key = load_pem_public_key(web_config.LOGIN_PUBLIC_KEY)
    sign = generate_sign(public_key, payload)

    # 2. 基于公共配置创建新的请求头字典。
    return {
        **web_config.WEB_HEADERS,
        "Authorization": authorization,
        "devicename": web_config.DEVICE_NAME,
        "sign": sign,
    }


def post(url: str, payload: dict, *, authorization: str) -> dict:
    """发送元仓网页请求，返回解析后的 JSON 响应。"""

    # 1. 读取固定的网页根地址，供公共请求函数校验目标域名。
    base_url = urlsplit(url_config.pub_config["web_base_url"]["url"])

    # 2. 使用即将发送的请求体生成请求头和签名。
    headers = _build_headers(payload, authorization)

    # 3. 发送原始请求体，沿用旧版网页采集的 15 秒超时。
    return post_json(
        url,
        payload,
        base_url=base_url,
        headers=headers,
        timeout=15,
    )