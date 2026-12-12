"""
-*- coding: utf-8 -*-
@File  : auth.py
@Author: 61ackPink
@Time : 2026/12/12 10:02
@Desc : 组装请求头、生成签名、发送请求
"""

from cryptography.hazmat.primitives.serialization import load_pem_public_key

from apps.integrations.warehouse.yc.common.http import YcRequestsError
from apps.integrations.warehouse.yc.config import url_config, web_config
from apps.integrations.warehouse.yc.web.client import post
from apps.integrations.warehouse.yc.web.crypto import encrypt_text


def login(username: str, password: str) -> str:
    """使用元仓网页账号登录，返回 Web Token。"""

    # 1. 使用元仓公钥加密密码。
    public_key = load_pem_public_key(web_config.LOGIN_PUBLIC_KEY)
    try:
        encrypted_password = encrypt_text(public_key, password)
    except ValueError:
        raise YcRequestsError(
            "yc_web_password_invalid",
            "无法按元仓网页登录规则加密密码，请检查密码长度。",
        ) from None

    # 2. 按元仓网页协议组装请求体，保留字段顺序供签名使用。
    payload = {
        "username": username,
        "password": encrypted_password,
        "deviceName": web_config.DEVICE_NAME,
    }
    response = post(
        url_config.web_config["login"]["url"],
        payload,
        authorization=web_config.LOGIN_AUTHORIZATION,
    )

    # 3. 校验登录业务状态，使用固定的错误提示。
    state = response.get("state")
    if not isinstance(state, str) or not state:
        raise YcRequestsError("yc_invalid_response", "元仓网页登录响应缺少状态字段。")
    if state == "000429":
        raise YcRequestsError("yc_web_login_rate_limited", "元仓登录请求过于频繁，请稍后重试。")
    if state != "000001":
        raise YcRequestsError("yc_web_login_rejected", "元仓网页登录失败，请检查网页账号和密码。")

    # 4. 读取并校验 Token，后续用于请求组合商品接口。
    data = response.get("data")
    token = data.get("token") if isinstance(data, dict) else None
    if not isinstance(token, str) or not token or not all("!" <= char <= "~" for char in token):
        raise YcRequestsError("yc_invalid_response", "元仓网页登录响应缺少有效的 Token。")

    return token