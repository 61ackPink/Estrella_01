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
from apps.integrations.services.credential_validator import (
    normalize_credentials,
    validate_credentials,
)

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
def create_connection(*, name: str, provider_code: str, credentials: dict, operator=None, audit_context=None, ) -> IntegrationConnection:
    """
    创建第三方连接，加密保存凭据并记录操作日志。

    Args:
        name: 连接名称。
        provider_code: 服务商编码。
        credentials: 按授权方式分组的凭据。
        operator: 当前操作用户。
        audit_context: 操作日志上下文。

    Returns:
        创建成功的第三方连接对象。
    """

    # 1. 检查连接名称。
    if not isinstance(name, str) or not name.strip():
        raise ValidationError({"name": "请填写连接名称。"})

    # 2. 检查服务商是否受支持。
    if provider_code not in IntegrationConnection.Provider.values:
        raise ValidationError({"provider_code": "请选择支持的服务商。"})

    # 3. 根据服务商的凭据配置，统一校验各授权方式的凭据。
    credentials = validate_credentials(provider_code, credentials)

    # 4. 加密全部凭据，并创建第三方连接。
    connection = IntegrationConnection(
        name=name.strip(),
        provider_code=provider_code,
        credential_ciphertext=encrypt_credentials(credentials),
    )

    connection.full_clean()
    connection.save()

    # 5. 记录操作日志，仅保存连接资料和凭据配置状态。
    #    禁止记录实际账号、密码及密钥。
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

    # 6. 返回创建成功的连接对象。
    return connection


@transaction.atomic
def update_connection(*, connection_id: int, updates: dict, operator=None, audit_context=None, ) -> IntegrationConnection:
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
def update_connection_credentials(
        *,
        connection_id: int,
        credentials: dict,
        operator=None,
        audit_context=None,
) -> IntegrationConnection:
    """
    按授权分组修改第三方连接凭据，并记录操作日志。

    Args:
        connection_id: 第三方连接 ID。
        credentials: 本次提交的完整授权分组，未提交的分组保持原样。
        operator: 当前操作用户。
        audit_context: 操作日志上下文。

    Returns:
        修改后的第三方连接对象。
    """

    if not isinstance(credentials, dict) or not credentials:
        raise ValidationError({"credentials": "请至少提交一组需要修改的凭据。"})

    # 1. 先锁定连接再读取凭据，避免同时修改不同分组时相互覆盖。
    connection = IntegrationConnection.objects.select_for_update().get(
        pk=connection_id
    )

    # 2. 解密原有凭据，兼容旧版未分组的 API 凭据。
    saved_credentials = normalize_credentials(
        connection.provider_code,
        decrypt_credentials(connection.credential_ciphertext),
    )

    # 3. 按分组整体替换。例如只提交 web 时，保留原有的 api 分组。
    #    同一分组内缺少的字段不能用旧值补齐。
    updated_credentials = {**saved_credentials, **credentials}
    validate_credentials(connection.provider_code, updated_credentials)

    # 4. 凭据没有变化时，保留原密文，避免重复写入和记录日志。
    if updated_credentials == saved_credentials:
        return connection

    # 5. 加密并保存全部分组，只更新凭据密文字段。
    connection.credential_ciphertext = encrypt_credentials(updated_credentials)
    connection.save(update_fields=["credential_ciphertext"])

    # 6. 只记录凭据已变更，不记录账号、密码、密钥或密文。
    create_operation_log(
        operator=operator,
        module="integrations",
        action="integration_connections.credentials",
        action_name="修改第三方连接凭据",
        target_type="integration_connection",
        target_id=connection.pk,
        target_name=connection.name,
        changes={"credentials_replaced": True},
        audit_context=audit_context,
    )
    return connection


def load_connection_access(connection_id: int, *, auth_type: str = "api", ) -> tuple[IntegrationConnection, dict, str]:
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


"""
前端提交新增连接请求
        ↓
ConnectionCreateSerializer
    检查请求字段和类型
        ↓
create_connection()
        ↓
validate_credentials()
    根据凭据配置校验
        ↓
encrypt_credentials()
    加密完整凭据
        ↓
保存数据库
        ↓
记录操作日志
        ↓
返回连接公开信息
"""
