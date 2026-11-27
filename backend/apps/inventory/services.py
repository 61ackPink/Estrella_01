"""
-*- coding: utf-8 -*-
@File  : services.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 保存库存配置并在同一事务内记录操作日志
"""

from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404

from apps.audit.models import OperationLog
from apps.audit.services import create_operation_log
from apps.inventory.erp.errors import ERPConnectionError
from apps.inventory.erp.registry import get_adapter
from common.database.integrity import is_unique_constraint_violation


class DuplicateConfigurationCode(Exception):
    """服务商或同一服务商的站点编码已存在。"""


class ConfigurationUnchanged(Exception):
    """提交的配置与数据库当前值相同。"""


@transaction.atomic
def create_configuration(model, data, *, target_type, label, operator, audit_context):
    """创建配置和日志。仅将匹配当前编码的唯一冲突转为业务错误。"""
    try:
        with transaction.atomic():
            instance = model.objects.create(**data)
    except IntegrityError as exc:
        if not is_unique_constraint_violation(exc):
            raise
        identity = {"code": data["code"]}
        if "provider" in data:
            identity["provider_id"] = data["provider"].pk
        if not model.objects.filter(**identity).exists():
            raise
        raise DuplicateConfigurationCode from exc

    changes = {"code": instance.code, "name": instance.name, "is_active": instance.is_active}
    for field in ("provider_id", "country_code", "adapter"):
        if hasattr(instance, field):
            changes[field] = getattr(instance, field)
    create_operation_log(
        operator=operator,
        module="inventory",
        action=f"{target_type}s.create",
        action_name=f"新增{label}",
        target_type=target_type,
        target_id=instance.pk,
        target_name=instance.name,
        changes=changes,
        audit_context=audit_context,
    )
    return instance


def check_erp_connection(connection, *, operator, audit_context):
    """先查 ERP，再记录结果。等待外部接口时不锁数据库。"""
    log = {
        "operator": operator,
        "module": "inventory",
        "action": "inventory_connections.test",
        "action_name": "测试海外仓连接",
        "target_type": "inventory_connection",
        "target_id": connection.pk,
        "target_name": connection.name,
        "audit_context": audit_context,
    }
    try:
        if not connection.is_active or not connection.provider.is_active:
            raise ERPConnectionError(
                "erp_connection_disabled", "服务商或连接已停用。", status_code=409,
            )
        warehouse_count = get_adapter(connection).check_connection()
    except ERPConnectionError as exc:
        create_operation_log(
            **log, result=OperationLog.Result.FAILED,
            failure_code=exc.code, failure_message=str(exc),
        )
        raise

    create_operation_log(**log, changes={"warehouse_count": warehouse_count})
    return warehouse_count


@transaction.atomic
def update_configuration(model, object_id, data, *, target_type, label, operator, audit_context):
    """锁定当前记录，再按实际差异写入资料和审计。"""
    instance = get_object_or_404(model.objects.select_for_update(), pk=object_id)
    changes = {}
    for field, after in data.items():
        before = getattr(instance, field)
        if before != after:
            changes[field] = {"before": before, "after": after}
            setattr(instance, field, after)
    if not changes:
        raise ConfigurationUnchanged

    instance.save(update_fields=[*changes, "updated_at"])
    # 日志只记配置名改过，不记改前和改后的名字。
    if "credential_profile" in changes:
        del changes["credential_profile"]
        changes["credential_profile_changed"] = True
    create_operation_log(
        operator=operator,
        module="inventory",
        action=f"{target_type}s.update",
        action_name=f"修改{label}",
        target_type=target_type,
        target_id=instance.pk,
        target_name=instance.name,
        changes=changes,
        audit_context=audit_context,
    )
    return instance
