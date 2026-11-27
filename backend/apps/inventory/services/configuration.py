"""
-*- coding: utf-8 -*-
@File  : configuration.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 保存库存配置并在同一事务记下操作日志
"""

from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404

from apps.audit.services import create_operation_log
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
