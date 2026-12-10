"""
-*- coding: utf-8 -*-
@File  : sync_service.py
@Author: 61ackPink
@Time : 2026/12/7 17:51
@Desc : 仓库同步
"""

from django.db import transaction

from apps.audit.services import create_operation_log
from apps.integrations.models import IntegrationConnection
from apps.integrations.warehouse.query import get_warehouses
from apps.warehouse.models.warehouse import Warehouse
from apps.warehouse.services.catalog_service import compare_catalogs


class WarehouseSyncConflictError(Exception):
    """查仓期间连接发生变化，本次清单不能入库。"""

@transaction.atomic
def sync_catalog(connection: IntegrationConnection, incoming: list[dict], *, operator=None, audit_context=None,) -> dict[str, int | list[str]]:
    """同步一条连接的仓库清单，在同一事务记录操作日志。"""

    # 1. 拿到服务商响应后，再锁定这条连接。
    locked_connection = (
        IntegrationConnection.objects.select_for_update()
        .only("id", "name", "is_active", "provider_code", "credential_ciphertext")
        .filter(pk=connection.pk)
        .first()
    )

    # 2. 确认这份清单仍属于当前连接。期间停用、换密钥或删除都会中止入库。
    if (
            locked_connection is None
            or not locked_connection.is_active
            or locked_connection.provider_code != connection.provider_code
            or locked_connection.credential_ciphertext != connection.credential_ciphertext
    ):
        raise WarehouseSyncConflictError("连接在查仓期间已变更，请重新同步。")

    current_by_code = {
        warehouse.warehouse_code: warehouse
        for warehouse in Warehouse.objects.filter(connection=locked_connection)
    }
    current = [
        {
            "warehouse_code": warehouse.warehouse_code,
            "name": warehouse.name,
            "site_code": warehouse.site_code,
        }
        for warehouse in current_by_code.values()
    ]
    changes = compare_catalogs(current, incoming)

    # 3. 新增仓库。启停状态使用模型的默认值。
    new_warehouses = [
        Warehouse(
            connection=locked_connection,
            warehouse_code=row["warehouse_code"],
            name=row.get("name"),
            site_code=row.get("site_code"),
        )
        for row in changes["added"]
    ]
    Warehouse.objects.bulk_create(new_warehouses)

    # 4. 只更新服务商提供的字段，保留本地启停状态。
    updated_warehouses = []
    for row in changes["updated"]:
        warehouse = current_by_code[row["warehouse_code"]]
        warehouse.name = row.get("name")
        warehouse.site_code = row.get("site_code")
        updated_warehouses.append(warehouse)

    Warehouse.objects.bulk_update(updated_warehouses, ["name", "site_code"])

    # 5. 缺失的仓库只记入结果，保留原有记录。日志只保存汇总数量。
    missing_codes = [row["warehouse_code"] for row in changes["missing"]]
    counts = {
        "added_count": len(new_warehouses),
        "updated_count": len(updated_warehouses),
    }
    create_operation_log(
        operator=operator,
        module="warehouse",
        action="warehouse.sync_catalog",
        action_name="同步仓库清单",
        target_type="integration_connection",
        target_id=locked_connection.pk,
        target_name=locked_connection.name,
        changes={
            **counts,
            "missing_count": len(missing_codes),
        },
        audit_context=audit_context,
    )
    return {**counts, "missing_codes": missing_codes}


def sync_connection_warehouses(connection_id: int, *, operator=None, audit_context=None,) -> dict[str, int | list[str]]:
    """按连接 ID 查仓，再把返回的仓库清单同步到本地。"""
    # 1. 向服务商查仓，取得连接和统一格式的仓库清单。
    connection, incoming = get_warehouses(connection_id)

    # 2. 把清单交给现有的同步函数，入库时检查连接状态并写操作日志。
    return sync_catalog(
        connection,
        incoming,
        operator=operator,
        audit_context=audit_context,
    )
