"""
-*- coding: utf-8 -*-
@File  : web_account_service.py
@Author: 61ackPink
@Time  : 2026/12/02
@Desc  : 按海外仓连接保存和读取网页采集账号
"""

from datetime import datetime

from django.db import transaction
from django.utils import timezone

from apps.data_collectors.models import WebCredential
from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.services.connection_access import get_active_connection
from apps.overseas_warehouse.services.credential_crypto import (
    decrypt_credentials,
    encrypt_credentials,
)


@transaction.atomic
def save_web_account(connection_id: int, username: str, password: str) -> datetime:
    """
    保存或替换当前连接的网页采集账号。

    Args:
        connection_id: 当前启用的海外仓连接 ID。
        username: 网页登录用户名，保存前去掉首尾空格。
        password: 网页登录密码，按输入原样保存。

    Returns:
        本次配置成功的时间。
    """
    if not isinstance(username, str) or not username.strip():
        raise ConnectionServiceError("web_account_required", "请输入网页账号。")
    if not isinstance(password, str) or not password:
        raise ConnectionServiceError("web_account_required", "请输入网页密码。")

    # 锁住连接，避免两个保存请求同时给同一个连接建凭据。
    connection = get_active_connection(connection_id, for_update=True)
    record = WebCredential.objects.filter(connection=connection).first()

    if record is None:
        record = WebCredential(connection=connection)
    else:
        # 先确认当前主密钥能读旧密文，避免部署密钥配错时覆盖原账号。
        decrypt_credentials(record.credential_ciphertext)

    record.credential_ciphertext = encrypt_credentials({
        "username": username.strip(),
        "password": password,
    })
    record.credentials_configured_at = timezone.now()
    record.save()

    return record.credentials_configured_at


def read_web_account(connection_id: int) -> tuple[str, str]:
    """
    读取并解密指定连接的网页采集账号。

    Args:
        connection_id: 采集任务使用的海外仓连接 ID。

    Returns:
        (用户名, 密码)，只交给后端网页登录客户端使用。
    """
    connection = get_active_connection(connection_id)
    record = WebCredential.objects.filter(connection=connection).first()
    if record is None:
        raise ConnectionServiceError("web_account_not_configured", "请先配置网页采集账号。")

    account = decrypt_credentials(record.credential_ciphertext)
    if isinstance(account, dict):
        username = account.get("username")
        password = account.get("password")
        if isinstance(username, str) and username.strip() and isinstance(password, str) and password:
            return username, password

    raise ConnectionServiceError("credentials_unreadable", "已保存的网页采集账号格式无效。")