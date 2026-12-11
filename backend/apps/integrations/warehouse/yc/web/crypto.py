"""
-*- coding: utf-8 -*-
@File  : crypto.py
@Author: 61ackPink
@Time : 2026/12/11 21:01
@Desc : 元仓网页接口 RSA 加密及请求签名
"""

from time import time_ns
from base64 import b64encode

from cryptography.hazmat.primitives.asymmetric import padding, rsa


def encrypt_text(public_key: rsa.RSAPublicKey, value: str) -> str:
    """
    使用元仓 RSA 公钥加密指定文本。

    Args:
        public_key: 已加载的 RSA 公钥对象。
        value: 需要加密的原始文本。

    Returns:
        Base64 编码后的密文字符串。
    """

    # 1. 将原始文本转换为 UTF-8 字节数据。
    data = value.encode("utf-8")

    # 2. 使用 RSA 公钥进行加密，采用 PKCS1v15 填充方式。
    encrypted_data = public_key.encrypt(
        data,
        padding.PKCS1v15(),
    )

    # 3. 将加密后的二进制数据转换为 Base64 编码。
    encoded_data = b64encode(encrypted_data)

    # 4. 转换为字符串并返回。
    return encoded_data.decode("ascii")
"""
原始文本
    ↓
UTF-8 编码
    ↓
RSA 公钥加密
    ↓
Base64 编码
    ↓
返回密文字符串
"""


def generate_sign(public_key: rsa.RSAPublicKey, payload: dict) -> str:
    """
    根据请求体字段顺序和当前时间戳生成元仓网页请求签名。

    Args:
        public_key: 已加载的 RSA 公钥对象。
        payload: 即将发送的请求体。

    Returns:
        加密后的请求签名字符串。
    """

    # 1. 获取当前毫秒时间戳。
    timestamp_ms = time_ns() // 1_000_000

    # 2. 按原始顺序获取请求体中的字段名称。
    fields = list(payload.keys())

    # 3. 追加时间戳参数，并使用 | 拼接签名原文。
    fields.append(f"_t&{timestamp_ms}")
    sign_text = "|".join(fields)

    # 4. 使用 RSA 公钥加密签名原文并返回。
    return encrypt_text(public_key, sign_text)