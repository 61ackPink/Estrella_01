"""
-*- coding: utf-8 -*-
@File  : sync.py
@Author: 61ackPink
@Time : 2026/12/7 17:51
@Desc : 仓库同步
"""

from django.db import transaction

from apps.audit.services import create_operation_log
from apps.integrations.models import IntegrationConnection
from apps.warehouse.models.warehouse import Warehouse
from apps.warehouse.services.catalog import compare_catalogs


@transaction.atomic
def sync_catalog(
    connection: IntegrationConnection,
    incoming: list[dict],
    *,
    operator=None,
    audit_context=None,
) -> dict[str, int | list[str]]:
    """同步一条连接的仓库清单，在同一事务记录操作日志。"""
    # 1. 锁定连接，让同一条连接的同步依次执行。
    locked_connection = (
        IntegrationConnection.objects.select_for_update()
        .only("id", "name")
        .get(pk=connection.pk)
    )

    # 2. 读取本地清单，找出新增、变更和缺失的仓库。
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
