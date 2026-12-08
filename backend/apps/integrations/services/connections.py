"""
-*- coding: utf-8 -*-
@File  : connections.py
@Author: 61ackPink
@Time : 2026/12/7 18:07
@Desc : 第三方连接的保存和读取
"""

from hashlib import sha256

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models.deletion import ProtectedError

from apps.audit.services import create_operation_log
from apps.integrations.models import IntegrationConnection
from apps.integrations.services.credential_crypto import (
    decrypt_credentials,
    encrypt_credentials,
)


class ConnectionInUseError(Exception):
    """连接仍被其他记录引用，无法删除。"""


@transaction.atomic
def create_connection(*, name: str, provider_code: str, credentials: dict, operator=None, audit_context=None,) -> IntegrationConnection:
    """
    创建连接 + 操作日志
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


@transaction.atomic
def update_connection(*, connection_id: int, updates: dict, operator=None, audit_context=None,) -> IntegrationConnection:
    """
    修改连接 + 操作日志
    Args:
        connection_id:
        updates:
        operator:
        audit_context:

    Returns:

    """
    allowed_fields = {"name", "is_active"}
    if not updates or updates.keys() - allowed_fields:
        raise ValidationError("请提交有效的连接修改字段。")

    # 1. 锁定这条连接。停用的连接也能查到，方便重新启用。
    connection = IntegrationConnection.objects.select_for_update().get(
        pk=connection_id
    )

    # 2. 记录原值，只设置调用方传入的字段。
    before_values = {field: getattr(connection, field) for field in updates}
    for field, value in updates.items():
        setattr(connection, field, value)

    connection.full_clean(exclude=["credential_ciphertext"])

    changes = {}
    for field, before in before_values.items():
        after = getattr(connection, field)
        if before != after:
            changes[field] = {"before": before, "after": after}

    if not changes:
        return connection

    # 3. 保存变更和操作日志。日志写失败时，修改也会回滚。
    connection.save(update_fields=list(changes))
    create_operation_log(
        operator=operator,
        module="integrations",
        action="integration_connections.update",
        action_name="修改第三方连接",
        target_type="integration_connection",
        target_id=connection.pk,
        target_name=connection.name,
        changes=changes,
        audit_context=audit_context,
    )
    return connection


@transaction.atomic
def delete_connection(
    *,
    connection_id: int,
    operator=None,
    audit_context=None,
) -> None:
    """删除指定连接，并在同一事务里写操作日志。"""
    # 1. 锁定连接，保存删除后仍要用来写日志的资料。
    connection = (
        IntegrationConnection.objects.select_for_update()
        .only("id", "name", "provider_code", "is_active")
        .get(pk=connection_id)
    )
    deleted_id = connection.pk
    deleted_name = connection.name
    changes = {
        "provider_code": connection.provider_code,
        "is_active": connection.is_active,
    }

    # 2. 仓库外键会保护仍在使用的连接。
    try:
        connection.delete()
    except ProtectedError:
        raise ConnectionInUseError("该连接仍有关联记录，无法删除。") from None

    # 3. 保存删除日志。日志写入失败时，删除也会回滚。
    create_operation_log(
        operator=operator,
        module="integrations",
        action="integration_connections.delete",
        action_name="删除第三方连接",
        target_type="integration_connection",
        target_id=deleted_id,
        target_name=deleted_name,
        changes=changes,
        audit_context=audit_context,
    )


def load_connection_access(connection_id: int,) -> tuple[IntegrationConnection, dict, str]:
    """
    读取一条已启用的连接，返回连接、凭据和凭据版本
    Args:
        connection_id: 连接的ID

    Returns:

    """
    # 1. 找到连接，确认它还能用于查仓
    try:
        connection = IntegrationConnection.objects.get(pk=connection_id)
    except IntegrationConnection.DoesNotExist:
        raise ValidationError({
            "connection_id": ValidationError(
                "第三方连接不存在。", code="connection_not_found",
            ),
        }) from None

    if not connection.is_active:
        raise ValidationError({
            "connection_id": ValidationError(
                "该第三方连接已停用。", code="connection_inactive",
            ),
        })

    # 2. 解密凭据，供后端客户端使用。
    ciphertext = connection.credential_ciphertext
    credentials = decrypt_credentials(ciphertext)

    # 3. 用密文摘要区分凭据版本，方便查仓时选择正确的 Token 缓存。
    credential_version = sha256(ciphertext.encode("ascii")).hexdigest()

    return connection, credentials, credential_version
