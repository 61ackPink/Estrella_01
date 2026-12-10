"""
-*- coding: utf-8 -*-
@File  : status_service.py
@Author: 61ackPink
@Time : 2026/12/8
@Desc : 保存仓库启停状态并记录操作日志
"""

from django.db import transaction

from apps.audit.services import create_operation_log
from apps.integrations.models import IntegrationConnection
from apps.warehouse.models import Warehouse, WarehouseDefault


class DefaultWarehouseDisableError(Exception):
    """停用仓库前，必须先清除或更换默认仓库。"""


@transaction.atomic
def change_warehouse_status(
    *,
    connection_id: int,
    warehouse_id: int,
    is_enabled: bool,
    operator=None,
    audit_context=None,
) -> Warehouse:
    """修改指定连接下的仓库启停状态。"""
    # 1. 先锁连接，再锁仓库，避免和默认仓库设置同时修改。
    connection = IntegrationConnection.objects.select_for_update().only("id").get(pk=connection_id)
    warehouse = Warehouse.objects.select_for_update().get(
        pk=warehouse_id,
        connection=connection,
    )
    previous_status = warehouse.is_enabled
    if previous_status == is_enabled:
        return warehouse

    # 2. 当前默认仓库必须先更换或清除，才能停用。
    if not is_enabled and WarehouseDefault.objects.select_for_update().filter(
        connection=connection,
        default_warehouse=warehouse,
    ).exists():
        raise DefaultWarehouseDisableError("请先更换或清除默认仓库，再停用该仓库。")

    # 3. 只保存本地启停状态。
    warehouse.is_enabled = is_enabled
    warehouse.save(update_fields=["is_enabled"])

    # 4. 状态变更和操作日志一起提交。
    create_operation_log(
        operator=operator,
        module="warehouse",
        action="warehouse.catalog.change_status",
        action_name="修改仓库启停状态",
        target_type="warehouse",
        target_id=warehouse.pk,
        target_name=warehouse.name or warehouse.warehouse_code,
        changes={"is_enabled": {"before": previous_status, "after": is_enabled}},
        audit_context=audit_context,
    )
    return warehouse
