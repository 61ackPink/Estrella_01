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

from apps.audit.services import create_operation_log
from apps.data_collectors.collectors.yc.client import login as login_yc
from apps.data_collectors.models import WebCredential
from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.models import OverseasWarehouseConnection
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
    return _decode_web_account(_get_web_account_record(connection))


def test_web_account(*, connection_id, operator, audit_context):
    """
    用这条连接已保存的网页账号登录一次，记录测试结果。

    Args:
        connection_id: 要测试的海外仓连接 ID。
        operator: 发起测试的操作人。
        audit_context: 操作日志需要的请求信息。

    Returns:
        登录成功状态和完成时间。
    """
    connection = get_active_connection(connection_id)
    if connection.provider_code != OverseasWarehouseConnection.Provider.YUANCANG:
        raise ConnectionServiceError("web_login_provider_unsupported", "这个服务商暂未接入网页登录。")

    record = _get_web_account_record(connection)
    username, password = _decode_web_account(record)
    login_yc(username, password)
    # 等登录时可能有人替换网页账号或停用连接，旧凭据的结果不能代表当前配置。
    if not WebCredential.objects.filter(
        pk=record.pk, credential_ciphertext=record.credential_ciphertext, connection__is_active=True,
    ).exists():
        raise ConnectionServiceError("connection_changed", "测试期间网页账号或连接已变更，请重新测试。")

    tested_at = timezone.localtime()
    create_operation_log(
        operator=operator, module="overseas_warehouse",
        action="overseas_warehouse_connections.test_web_account", action_name="测试网页采集账号",
        target_type="overseas_warehouse_connection", target_id=connection.pk,
        target_name=connection.name, audit_context=audit_context,
    )
    return {"status": "success", "tested_at": tested_at.isoformat()}


def _get_web_account_record(connection) -> WebCredential:
    """
    找到当前连接的网页凭据记录。

    Args:
        connection: 已确认启用的海外仓连接。

    Returns:
        对应的密文记录，未配置时抛出业务错误。
    """
    record = WebCredential.objects.filter(connection=connection).first()
    if record is None:
        raise ConnectionServiceError("web_account_not_configured", "请先配置网页采集账号。")
    return record


def _decode_web_account(record: WebCredential) -> tuple[str, str]:
    """
    解密保存的网页凭据，核对是否有用户名和密码。

    Args:
        record: 当前连接的网页凭据记录。

    Returns:
        只供后端客户端使用的用户名和密码。
    """
    account = decrypt_credentials(record.credential_ciphertext)
    if isinstance(account, dict):
        username = account.get("username")
        password = account.get("password")
        if isinstance(username, str) and username.strip() and isinstance(password, str) and password:
            return username, password

    raise ConnectionServiceError("credentials_unreadable", "已保存的网页采集账号格式无效。")
