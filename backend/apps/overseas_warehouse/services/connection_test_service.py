"""
-*- coding: utf-8 -*-
@File  : connection_test_service.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 用已保存的凭据测试元仓连接并记录结果
"""

from hashlib import sha256
from time import perf_counter

from django.utils import timezone

from apps.audit.services import create_operation_log
from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.models import OverseasWarehouseConnection
from apps.overseas_warehouse.providers.yc.adapter import YuanCangAdapter
from apps.overseas_warehouse.services.connection_service import read_credentials


def test_saved_connection(*, connection_id, operator, audit_context):
    """读取当前连接，验证元仓权限，记录成功时间和各段耗时。"""
    started = perf_counter()
    try:
        connection = OverseasWarehouseConnection.objects.get(pk=connection_id)
    except OverseasWarehouseConnection.DoesNotExist:
        raise ConnectionServiceError("connection_not_found", "海外仓连接不存在。") from None
    if not connection.is_active:
        raise ConnectionServiceError("connection_inactive", "请先启用这条海外仓连接。")

    credentials = read_credentials(connection)
    # 每次换密都会生成新密文，用它的摘要区分凭据版本。缓存键也不用放明文。
    version = sha256(connection.credential_ciphertext.encode("ascii")).hexdigest()
    timings = YuanCangAdapter(
        credentials=credentials, cache_key=f"{connection.pk}:{version}",
    ).test_connection()

    # 网络请求期间允许编辑连接，完成后再确认本次结果对应的凭据仍然有效。
    if not OverseasWarehouseConnection.objects.filter(
        pk=connection.pk, is_active=True, credential_ciphertext=connection.credential_ciphertext,
    ).exists():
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
