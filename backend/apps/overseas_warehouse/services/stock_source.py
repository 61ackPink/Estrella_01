"""
-*- coding: utf-8 -*-
@File  : stock_source.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 登记仓库来源并维护站点绑定
"""

from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404

from apps.audit.services import create_operation_log
from apps.overseas_warehouse.models import (
    InventoryConnection,
    InventorySite,
    InventoryStockSource,
)
from apps.overseas_warehouse.services.configuration import ConfigurationUnchanged
from common.database.integrity import is_unique_constraint_violation


class StockSourceConfigurationError(Exception):
    def __init__(self, code, message, status_code=400):
        super().__init__(message)
        self.code = code
        self.status_code = status_code


def _check_site(site_id, provider_id):
    if site_id is None:
        return
    if not InventorySite.objects.filter(pk=site_id, provider_id=provider_id).exists():
        raise StockSourceConfigurationError(
            "inventory_stock_source_invalid_site", "请选择该连接所属服务商的平台站点。",
        )


def _log_change(source, action, action_name, changes, *, operator, audit_context):
    create_operation_log(
        operator=operator,
        module="inventory",
        action=f"inventory_stock_sources.{action}",
        action_name=action_name,
        target_type="inventory_stock_source",
        target_id=source.pk,
        target_name=source.warehouse_code,
        changes=changes,
        audit_context=audit_context,
    )


@transaction.atomic
def create_stock_source(*, connection_id, warehouse_code, operator, audit_context,
                        site_id=None, external_site_code=""):
    connection = InventoryConnection.objects.filter(pk=connection_id).first()
    if connection is None:
        raise StockSourceConfigurationError(
            "inventory_stock_source_invalid_connection", "请选择已登记的海外仓连接。",
        )
    _check_site(site_id, connection.provider_id)
    try:
        # 让数据库拦住同时登记同一仓库的请求，避免出现两条来源。
        source = InventoryStockSource.objects.create(
            connection=connection, warehouse_code=warehouse_code,
            site_id=site_id, external_site_code=external_site_code,
        )
    except IntegrityError as exc:
        if not is_unique_constraint_violation(exc):
            raise
        raise StockSourceConfigurationError(
            "inventory_stock_source_conflict", "该连接已登记此仓库。", status_code=409,
        ) from exc
    _log_change(
        source, "create", "登记仓库来源",
        {
            "connection_id": connection_id, "warehouse_code": warehouse_code,
            "site_id": site_id, "external_site_code": external_site_code,
        },
        operator=operator, audit_context=audit_context,
    )
    return source


@transaction.atomic
def update_stock_source_binding(*, source_id, binding, operator, audit_context):
    # 和刷新共用同一条仓库来源锁。刷新结束时会重新核对绑定范围。
    source = get_object_or_404(InventoryStockSource.objects.select_for_update(), pk=source_id)
    if "site_id" in binding:
        _check_site(binding["site_id"], source.connection.provider_id)
    changes = {}
    for field, value in binding.items():
        previous = getattr(source, field)
        if previous != value:
            changes[field] = {"before": previous, "after": value}
            setattr(source, field, value)
    if not changes:
        raise ConfigurationUnchanged

    source.save(update_fields=[*changes, "updated_at"])
    _log_change(
        source, "update", "修改仓库站点绑定", changes,
        operator=operator, audit_context=audit_context,
    )
    return source
