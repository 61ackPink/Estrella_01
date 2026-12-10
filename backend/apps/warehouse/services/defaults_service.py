"""
-*- coding: utf-8 -*-
@File  : defaults_service.py
@Author: 61ackPink
@Time : 2026/12/8
@Desc : 查看、设置和清除连接的默认仓库
"""

from django.db import transaction

from apps.audit.services import create_operation_log
from apps.integrations.models import IntegrationConnection
from apps.warehouse.models import Warehouse, WarehouseDefault


class DefaultWarehouseUnavailableError(Exception):
    """所选仓库已停用，不能设为默认仓库。"""


def get_warehouse_default(connection_id: int) -> Warehouse | None:
    """返回连接当前选中的仓库，未设置时返回 None。"""
    connection = IntegrationConnection.objects.select_related(
        "warehouse_default__default_warehouse",
    ).defer("credential_ciphertext").get(pk=connection_id)
    defaults = getattr(connection, "warehouse_default", None)
    return defaults.default_warehouse if defaults else None


@transaction.atomic
def save_warehouse_default(
    *,
    connection_id: int,
    default_warehouse_id: int | None,
    operator=None,
    audit_context=None,
) -> Warehouse | None:
    """设置或清除默认仓库，并记录实际变更。"""
    # 1. 先锁连接，和仓库启停使用同一把锁。
    connection = IntegrationConnection.objects.select_for_update().only("id", "name").get(pk=connection_id)
    defaults = WarehouseDefault.objects.select_for_update().filter(connection=connection).first()

    # 2. 传仓库 ID 时，只能选择本连接下已启用的仓库。
    warehouse = None
    if default_warehouse_id is not None:
        warehouse = Warehouse.objects.select_for_update().get(pk=default_warehouse_id, connection=connection)
        if not warehouse.is_enabled:
            raise DefaultWarehouseUnavailableError("所选仓库已停用，不能设为默认仓库。")

    # 3. 相同设置直接返回；传空时清除已有默认仓库。
    if defaults is None:
        defaults = WarehouseDefault(connection=connection)
    if defaults.default_warehouse_id == default_warehouse_id:
        return warehouse

    previous = defaults.default_warehouse
    defaults.default_warehouse = warehouse
    defaults.save()

    # 4. 设置和操作日志一起提交，日志用仓库编码标明选了哪个仓库。
    create_operation_log(
        operator=operator,
        module="warehouse",
        action="warehouse.defaults.change",
        action_name="修改默认仓库",
        target_type="integration_connection",
        target_id=connection.pk,
        target_name=connection.name,
        changes={"default_warehouse_code": {
            "before": previous.warehouse_code if previous else None,
            "after": warehouse.warehouse_code if warehouse else None,
        }},
        audit_context=audit_context,
    )
    return warehouse
