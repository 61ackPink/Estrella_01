"""
-*- coding: utf-8 -*-
@File  : connection_test_service.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 用已保存的凭据测试海外仓连接并记录结果
"""

from time import perf_counter

from django.utils import timezone

from apps.audit.services import create_operation_log
from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.services.connection_access import (
    build_provider_adapter,
    connection_is_current,
    get_active_connection,
)


def test_saved_connection(*, connection_id, operator, audit_context):
    """验证当前连接的授权和查仓权限，记录成功时间和各段耗时。"""
    started = perf_counter()
    connection = get_active_connection(connection_id)
    timings = build_provider_adapter(connection).test_connection()
    if not connection_is_current(connection):
        raise ConnectionServiceError("connection_changed", "测试期间连接已变更，请重新测试。")

    tested_at = timezone.localtime()
    create_operation_log(
        operator=operator, module="overseas_warehouse",
        action="overseas_warehouse_connections.test", action_name="测试海外仓连接",
        target_type="overseas_warehouse_connection", target_id=connection.pk,
        target_name=connection.name, audit_context=audit_context,
        changes={
            "authorization_ms": timings.authorization_ms,
            "warehouse_ms": timings.warehouse_ms,
            "test_duration_ms": round((perf_counter() - started) * 1000),
        },
    )
    return {"status": "success", "tested_at": tested_at.isoformat()}
