"""
-*- coding: utf-8 -*-
@File  : connection_service.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 创建连接、按需替换凭据并供后端内部读取
"""

from dataclasses import dataclass

from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.utils import timezone

from apps.audit.services import create_operation_log
from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.models import OverseasWarehouseConnection
from apps.overseas_warehouse.services.credential_crypto import (
    decrypt_credentials,
    encrypt_credentials,
)
from common.database import is_unique_constraint_violation


@dataclass(frozen=True, repr=False)
class YuanCangCredentials:
    """把元仓的两项凭据放在一起，供后端发起授权时使用。"""
    # 禁用自动生成的 repr，排查问题时打印对象也不会顺手把凭据带出来。
    app_key: str
    app_secret: str


@transaction.atomic
def create_connection(
    *, provider_code, name, app_key, app_secret, is_active=True, operator=None, audit_context=None,
):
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
    if operator is not None:
        _log_change(connection, operator, audit_context, "create", {
            "provider_code": connection.provider_code,
            "is_active": connection.is_active,
            "credentials_configured": True,
        })
    return connection


@transaction.atomic
def update_connection(
    *, connection_id, name=None, is_active=None, app_key="", app_secret="",
    operator=None, audit_context=None,
):
    """修改普通配置或替换整组凭据。服务商创建后固定。"""
    try:
        # 先锁住旧记录，避免两次编辑同时拿着旧数据，后保存的请求覆盖前一次修改。
        connection = OverseasWarehouseConnection.objects.select_for_update().get(pk=connection_id)
    except OverseasWarehouseConnection.DoesNotExist:
        raise ConnectionServiceError("connection_not_found", "海外仓连接不存在。") from None

    changes = {}
    for field, value, validate in (
        ("name", name, _validate_name),
        ("is_active", is_active, _validate_active),
    ):
        if value is None:
            continue
        value = validate(value)
        before = getattr(connection, field)
        if value != before:
            changes[field] = {"before": before, "after": value}
            setattr(connection, field, value)
    changed_fields = list(changes)

    # 两项都留空就保留原密文和设置时间。只改名称或状态时也不需要主密钥。
    if not (_is_blank(app_key) and _is_blank(app_secret)):
        credentials = _validate_credentials(app_key, app_secret)
        # 先确认当前主密钥能读原凭据，避免部署误配后把旧凭据覆盖掉。
        read_credentials(connection)
        _set_credentials(connection, credentials)
        # 新凭据可能指向另一个账号，原账号查到的仓库不能继续作为开仓依据。
        connection.warehouses_synced_at = None
        connection.synced_warehouses.filter(is_available=True).update(is_available=False)
        changed_fields.extend(["credential_ciphertext", "credentials_configured_at", "warehouses_synced_at"])
        changes["credentials_replaced"] = True

    if not changed_fields and operator is not None:
        raise ConnectionServiceError("connection_no_changes", "连接配置没有变化。")
    if changed_fields:
        _save_connection(connection, update_fields=[*changed_fields, "updated_at"])
        if operator is not None:
            _log_change(connection, operator, audit_context, "update", changes)
    return connection


@transaction.atomic
def delete_connection(*, connection_id, operator, audit_context=None):
    """按编号删除本地连接，成功时一起写入操作日志并返回原编号。"""
    try:
        # 删除和修改都先锁连接，让两种操作按顺序执行。日志只需要普通资料。
        connection = OverseasWarehouseConnection.objects.select_for_update().only(
            "id", "name", "provider_code", "is_active",
        ).get(pk=connection_id)
    except OverseasWarehouseConnection.DoesNotExist:
        raise ConnectionServiceError("connection_not_found", "海外仓连接不存在。") from None

    # Django 删除后会清空对象的主键，先记住编号，日志以后还能定位到原连接。
    deleted_id = connection.pk
    try:
        connection.delete()
    except ProtectedError:
        # 将来有其他业务保护这条连接时，告诉管理员先处理引用，别把外键异常直接返回。
        raise ConnectionServiceError(
            "connection_in_use", "该连接仍被其他业务使用，请先处理相关配置。",
        ) from None

    # 如果日志写不进去，整个事务回滚，避免连接已经消失却查不到删除记录。
    create_operation_log(
        operator=operator,
        module="overseas_warehouse",
        action="overseas_warehouse_connections.delete",
        action_name="删除海外仓连接",
        target_type="overseas_warehouse_connection",
        target_id=deleted_id,
        target_name=connection.name,
        changes={"provider_code": connection.provider_code, "is_active": connection.is_active},
        audit_context=audit_context,
    )
    return deleted_id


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
    """把空字符串和全是空格的字符串当作留空，其他类型交给校验处理。"""
    return isinstance(value, str) and not value.strip()


def _log_change(connection, operator, audit_context, action, changes):
    """在保存事务里写成功日志，方便追查谁创建了连接或修改了配置。"""
    # 配置和成功日志一起提交。凭据变化只记一个标记，明文和密文都不传给日志。
    create_operation_log(
        operator=operator,
        module="overseas_warehouse",
        action=f"overseas_warehouse_connections.{action}",
        action_name="创建海外仓连接" if action == "create" else "修改海外仓连接",
        target_type="overseas_warehouse_connection",
        target_id=connection.pk,
        target_name=connection.name,
        changes=changes,
        audit_context=audit_context,
    )


def _validate_credentials(app_key, app_secret):
    """确认元仓的两项凭据都已填写，再把它们整理为内部对象。"""
    if any(not isinstance(value, str) or _is_blank(value) for value in (app_key, app_secret)):
        raise ConnectionServiceError(
            "credentials_pair_required", "请同时填写 App Key 和 App Secret。",
        )
    # 空白字符串代表没填。有内容的凭据按原值保存，避免擅自改动供应商签发的值。
    return YuanCangCredentials(app_key, app_secret)


def _validate_name(name):
    """去掉名称首尾空格，再检查长度，避免靠多打空格绕过重名检查。"""
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 100:
        raise ConnectionServiceError("connection_name_invalid", "连接名称须为 1 到 100 个字符。")
    return name.strip()


def _validate_active(is_active):
    """确认启用状态是布尔值，避免把字符串 false 当成启用。"""
    if not isinstance(is_active, bool):
        raise ConnectionServiceError("connection_status_invalid", "连接启用状态必须是布尔值。")
    return is_active


def _set_credentials(connection, credentials):
    """给连接设置新密文和设置时间，由调用方一起保存。"""
    connection.credential_ciphertext = encrypt_credentials(
        {"app_key": credentials.app_key, "app_secret": credentials.app_secret},
    )
    connection.credentials_configured_at = timezone.now()


def _save_connection(connection, **kwargs):
    """写入连接，并把重名或其他数据库约束错误转成安全提示。"""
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
