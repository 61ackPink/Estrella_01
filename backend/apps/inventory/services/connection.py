"""
-*- coding: utf-8 -*-
@File  : connection.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 测试 ERP 连接并记录结果
"""

from apps.audit.models import OperationLog
from apps.audit.services import create_operation_log
from apps.overseas_warehouse.providers.contracts.errors import ERPConnectionError
from apps.overseas_warehouse.providers.registry import get_adapter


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
        warehouse_count = get_adapter(connection.adapter, connection.credential_profile).check_connection()
    except ERPConnectionError as exc:
        create_operation_log(
            **log, result=OperationLog.Result.FAILED,
            failure_code=exc.code, failure_message=str(exc),
        )
        raise

    create_operation_log(**log, changes={"warehouse_count": warehouse_count})
    return warehouse_count
