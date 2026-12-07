"""
-*- coding: utf-8 -*-
@File  : credential_crypto.py
@Author: 61ackPink
@Time : 2026/12/7 18:00
@Desc : 数据库里怎么安全地存第三方账号的密钥
"""
import json
import os

from cryptography.fernet import Fernet, InvalidToken


class CredentialCryptoError(ValueError):
    """第三方连接凭据无法加密或读取。"""


def _get_cipher() -> Fernet:
    """读取部署环境中的 Fernet 密钥。"""
    key = os.environ.get("INTEGRATIONS_CREDENTIAL_KEY", "").strip()
    if not key:
        # 终端执行：python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode('ascii'))"
        raise CredentialCryptoError("未配置第三方连接凭据的加密密钥。")

    try:
        return Fernet(key.encode("ascii"))
    except ValueError:
        raise CredentialCryptoError("第三方连接凭据的加密密钥格式无效。") from None


def encrypt_credentials(credentials: dict) -> str:
    """将凭据字典加密为可写入数据库的密文字符串。"""
    if not isinstance(credentials, dict):
        raise CredentialCryptoError("第三方连接凭据必须是字典。")

    cipher = _get_cipher()
    try:
        payload = json.dumps(credentials, ensure_ascii=False).encode("utf-8")
    except (TypeError, ValueError):
        raise CredentialCryptoError("第三方连接凭据无法转成 JSON。") from None

    return cipher.encrypt(payload).decode("ascii")


def decrypt_credentials(ciphertext: str) -> dict:
    """将数据库里的凭据密文还原成字典。"""
    cipher = _get_cipher()
    try:
        payload = cipher.decrypt(ciphertext.encode("ascii"))
        credentials = json.loads(payload)
    except (InvalidToken, ValueError):
        raise CredentialCryptoError("第三方连接凭据无法解密。") from None

    if not isinstance(credentials, dict):
        raise CredentialCryptoError("解密后的第三方连接凭据格式不正确。")

    return credentials