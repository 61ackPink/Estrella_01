"""
-*- coding: utf-8 -*-
@File  : connection_service.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 创建连接、按需替换凭据并供后端内部读取
"""

from dataclasses import dataclass

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.models import OverseasWarehouseConnection
from apps.overseas_warehouse.services.credential_crypto import (
    decrypt_credentials,
    encrypt_credentials,
)
from common.database import is_unique_constraint_violation


@dataclass(frozen=True, repr=False)
class YuanCangCredentials:
    # 禁用自动生成的 repr，排查问题时打印对象也不会顺手把凭据带出来。
    app_key: str
    app_secret: str


def create_connection(*, provider_code, name, app_key, app_secret, is_active=True):
    """新建连接时，必须一次给齐元仓的两项凭据。"""
    if provider_code != OverseasWarehouseConnection.Provider.YUANCANG:
        raise ConnectionServiceError("provider_unsupported", "请选择支持的海外仓服务商。")

    connection = OverseasWarehouseConnection(
        provider_code=provider_code,
        name=_validate_name(name),
        is_active=_validate_active(is_active),
    )
    _set_credentials(connection, _validate_credentials(app_key, app_secret))
    _save_connection(connection)
    return connection


@transaction.atomic
def update_connection(*, connection_id, name=None, is_active=None, app_key="", app_secret=""):
    """修改普通配置或替换整组凭据。服务商创建后固定。"""
    try:
        # 先锁住旧记录，避免两次编辑同时拿着旧数据，后保存的请求覆盖前一次修改。
        connection = OverseasWarehouseConnection.objects.select_for_update().get(pk=connection_id)
    except OverseasWarehouseConnection.DoesNotExist:
        raise ConnectionServiceError("connection_not_found", "海外仓连接不存在。") from None

    changed_fields = []
    if name is not None:
        connection.name = _validate_name(name)
        changed_fields.append("name")
    if is_active is not None:
        connection.is_active = _validate_active(is_active)
        changed_fields.append("is_active")

    # 两项都留空就保留原密文和设置时间。只改名称或状态时也不需要主密钥。
    if not (_is_blank(app_key) and _is_blank(app_secret)):
        credentials = _validate_credentials(app_key, app_secret)
        # 先确认当前主密钥能读原凭据，避免部署误配后把旧凭据覆盖掉。
        read_credentials(connection)
        _set_credentials(connection, credentials)
        changed_fields.extend(["credential_ciphertext", "credentials_configured_at"])

    if changed_fields:
        _save_connection(connection, update_fields=[*changed_fields, "updated_at"])
    return connection


def read_credentials(connection):
    """只供后端调用，通常在适配器发出请求前读取。"""
    if connection.provider_code != OverseasWarehouseConnection.Provider.YUANCANG:
        raise ConnectionServiceError("provider_unsupported", "该海外仓服务商暂不支持读取凭据。")

    values = decrypt_credentials(connection.credential_ciphertext)
    if isinstance(values, dict):
        try:
            return _validate_credentials(values.get("app_key"), values.get("app_secret"))
        except ConnectionServiceError:
            pass
    raise ConnectionServiceError("credentials_unreadable", "已保存的海外仓凭据格式无效。")


def _is_blank(value):
    return isinstance(value, str) and not value.strip()


def _validate_credentials(app_key, app_secret):
    if any(not isinstance(value, str) or _is_blank(value) for value in (app_key, app_secret)):
        raise ConnectionServiceError(
            "credentials_pair_required", "请同时填写 App Key 和 App Secret。",
        )
    # 空白字符串代表没填。有内容的凭据按原值保存，避免擅自改动供应商签发的值。
    return YuanCangCredentials(app_key, app_secret)


def _validate_name(name):
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 100:
        raise ConnectionServiceError("connection_name_invalid", "连接名称须为 1 到 100 个字符。")
    return name.strip()


def _validate_active(is_active):
    if not isinstance(is_active, bool):
        raise ConnectionServiceError("connection_status_invalid", "连接启用状态必须是布尔值。")
    return is_active


def _set_credentials(connection, credentials):
    connection.credential_ciphertext = encrypt_credentials(
        {"app_key": credentials.app_key, "app_secret": credentials.app_secret},
    )
    connection.credentials_configured_at = timezone.now()


def _save_connection(connection, **kwargs):
    try:
        # 等保存点回滚后再判断重复名称，外层更新事务仍可正常收尾。
        with transaction.atomic():
            connection.save(**kwargs)
    except IntegrityError as exc:
        if is_unique_constraint_violation(exc) and OverseasWarehouseConnection.objects.filter(
            provider_code=connection.provider_code,
            name=connection.name,
        ).exclude(pk=connection.pk).exists():
            raise ConnectionServiceError(
                "connection_name_conflict", "这个服务商下已有同名连接。",
            ) from None
        raise ConnectionServiceError("connection_save_failed", "海外仓连接保存失败。") from None
