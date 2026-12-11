"""
-*- coding: utf-8 -*-
@File  : connections.py
@Author: 61ackPink
@Time : 2026/12/7 18:07
@Desc : 第三方连接的保存和读取
"""

import json

from django.utils.crypto import salted_hmac

from apps.integrations.config import credential_config
from apps.integrations.services.credential_validator import normalize_credentials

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


def load_connection_access(connection_id: int, *, auth_type: str = "api",) -> tuple[IntegrationConnection, dict, str]:
    """
    读取已启用的第三方连接，并获取指定授权方式的凭据。

    Args:
        connection_id: 第三方连接 ID。
        auth_type: 授权方式，默认使用 api。

    Returns:
        connection: 第三方连接对象。
        credentials: 指定授权方式的凭据字典。
        credential_version: 当前授权方式的凭据版本。
    """

    # 1. 查询第三方连接。
    try:
        connection = IntegrationConnection.objects.get(pk=connection_id)

    except IntegrationConnection.DoesNotExist:
        raise ValidationError({
            "connection_id": ValidationError(
                "第三方连接不存在。",
                code="connection_not_found",
            ),
        }) from None

    # 2. 检查连接是否启用。
    if not connection.is_active:
        raise ValidationError({
            "connection_id": ValidationError(
                "该第三方连接已停用。",
                code="connection_inactive",
            ),
        })

    # 3. 检查当前服务商是否支持指定的授权方式。
    config = credential_config.provider.get(connection.provider_code, {})

    if auth_type not in config:
        raise ValidationError({
            "credentials": f"当前服务商不支持 {auth_type} 授权方式。"
        })

    # 4. 解密数据库中保存的全部凭据。
    all_credentials = decrypt_credentials(
        connection.credential_ciphertext
    )

    # 5. 兼容新旧凭据结构，并校验凭据。
    all_credentials = normalize_credentials(
        connection.provider_code,
        all_credentials,
    )

    # 6. 获取指定授权方式的凭据。
    credentials = all_credentials.get(auth_type)

    if credentials is None:
        raise ValidationError({
            "credentials": f"当前连接尚未配置 {auth_type} 授权凭据。"
        })

    # 7. 将当前授权方式的凭据转换为固定顺序的 JSON 字符串。
    #    避免字典字段顺序变化导致凭据版本发生变化。
    credential_data = json.dumps(
        credentials,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )

    # 8. 单独生成当前授权方式的凭据版本。
    #    API 和 Web 凭据相互独立，方便管理各自的缓存。
    credential_version = salted_hmac(
        f"integrations.credentials.{connection.provider_code}.{auth_type}",
        credential_data,
        algorithm="sha256",
    ).hexdigest()

    return connection, credentials, credential_version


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
