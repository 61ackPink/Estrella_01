"""
-*- coding: utf-8 -*-
@File  : credential_crypto.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 使用部署主密钥加密和解密海外仓凭据
"""

import base64
import json
import os

from cryptography.fernet import Fernet, InvalidToken

from apps.overseas_warehouse.exceptions import ConnectionServiceError


def _cipher():
    """从部署环境读取并校验 Fernet 主密钥，返回本次加解密要用的对象。"""
    # 用独立主密钥，避免 Django 或 JWT 换密时海外仓凭据也读不出来。
    key = os.environ.get("OVERSEAS_WAREHOUSE_CREDENTIAL_KEY", "").strip()
    try:
        key_bytes = key.encode("ascii")
        decoded = base64.b64decode(key_bytes, altchars=b"-_", validate=True)
        if base64.urlsafe_b64encode(decoded) != key_bytes:
            raise ValueError
        return Fernet(key_bytes)
    except ValueError:
        raise ConnectionServiceError(
            "credential_key_invalid", "海外仓凭据加密主密钥缺失或格式无效。",
        ) from None


def encrypt_credentials(values):
    """把整组凭据转成 JSON，再生成可以写入数据库的密文字符串。"""
    """加密凭据"""
    payload = json.dumps(values, ensure_ascii=True).encode("utf-8")
    return _cipher().encrypt(payload).decode("ascii")


def decrypt_credentials(ciphertext):
    """用部署主密钥读取密文，返回原来的 JSON 数据。"""
    """解密凭据"""
    cipher = _cipher()
    try:
        return json.loads(cipher.decrypt(ciphertext))
    except (InvalidToken, ValueError):
        # 错误里不传密文或底层异常，调用方只需要知道这次读不了。
        raise ConnectionServiceError(
            "credentials_unreadable", "海外仓凭据无法读取，请检查部署主密钥或凭据数据。",
        ) from None
