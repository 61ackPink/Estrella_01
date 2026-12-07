"""
-*- coding: utf-8 -*-
@File  : connections.py
@Author: 61ackPink
@Time : 2026/12/7 18:07
@Desc : 第三方连接的保存和读取
"""

from django.core.exceptions import ValidationError
from django.db import transaction

from apps.audit.services import create_operation_log
from apps.integrations.models import IntegrationConnection
from apps.integrations.services.credential_crypto import encrypt_credentials


@transaction.atomic
def create_connection(*, name: str, provider_code: str, credentials: dict, operator=None, audit_context=None,) -> IntegrationConnection:
    """
    校验并保存连接，在同一事务写入操作日志
    Args:
        name: 连接名
        provider_code: 服务商代码
        credentials: 凭据
        operator: 操作者
        audit_context:

    Returns:

    """
    # 1. 检查连接名称、服务商和凭据。
    if not isinstance(name, str) or not name.strip():
        raise ValidationError({"name": "请填写连接名称。"})

    if provider_code not in IntegrationConnection.Provider.values:
        raise ValidationError({"provider_code": "请选择支持的服务商。"})

    if not isinstance(credentials, dict):
        raise ValidationError({"credentials": "凭据必须是字典。"})

    if provider_code == IntegrationConnection.Provider.YC:
        for field in ("app_key", "app_secret"):
            value = credentials.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ValidationError({"credentials": f"请填写元仓的 {field}。"})

    # 2. 加密凭据并保存连接。
    connection = IntegrationConnection(
        name=name.strip(),
        provider_code=provider_code,
        credential_ciphertext=encrypt_credentials(credentials),
    )
    connection.full_clean()
    connection.save()

    # 3. 只记录连接资料和凭据配置状态。
    create_operation_log(
        operator=operator,
        module="integrations",
        action="integration_connections.create",
        action_name="新增第三方连接",
        target_type="integration_connection",
        target_id=connection.pk,
        target_name=connection.name,
        changes={
            "provider_code": connection.provider_code,
            "is_active": connection.is_active,
            "credentials_configured": True,
        },
        audit_context=audit_context,
    )
    return connection
