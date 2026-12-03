"""
-*- coding: utf-8 -*-
@File  : bundle_sync_service.py
@Author: 61ackPink
@Time  : 2026/12/03
@Desc  : 读取完整组合关系后同步到本地
"""

from datetime import date

from django.db import transaction

from apps.audit.services import create_operation_log
from apps.data_collectors.models import WebCredential
from apps.data_collectors.services.bundle_collection_service import collect_bundle_history
from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.services.bundle_mapping_service import save_bundle_mappings
from apps.overseas_warehouse.services.connection_access import connection_is_current, get_active_connection


SYNC_BUNDLES_ACTION = "sync_bundles"
SYNC_BUNDLES_ACTION_NAME = "同步组合商品"


def sync_bundle_history(
    connection_id: int, *, end_date: date, start_date: date | None = None, page_size: int = 20,
    operator=None, audit_context=None,
) -> dict:
    """
    先读完所有日期段，再把组合关系一起保存到本地。

    Args:
        connection_id: 这次同步使用的海外仓连接 ID。
        end_date: 采集截止日，包含当天。
        start_date: 采集起始日，省略时沿用配置。
        page_size: 每页从元仓读取的组合条数。
        operator: 发起手动同步的人，传入时保存操作日志。
        audit_context: 操作日志使用的请求信息。

    Returns:
        采集条数、日期段数、页数，以及新增、更新和保留原样的条数。
    """
    connection = get_active_connection(connection_id)
    account = WebCredential.objects.filter(connection=connection).values("id", "credentials_configured_at").first()
    if account is None:
        raise ConnectionServiceError("web_account_not_configured", "请先配置网页采集账号。")

    # 读元仓时不锁库。所有日期段都成功，再开事务写本地。
    collected = collect_bundle_history(connection_id, start_date=start_date, end_date=end_date, page_size=page_size)
    with transaction.atomic():
        current = get_active_connection(connection_id, for_update=True)
        # 保存网页账号也会锁这条连接，复核后到保存结束都不会混入另一套凭据。
        if not connection_is_current(connection) or not WebCredential.objects.filter(connection=current, **account).exists():
            raise ConnectionServiceError("connection_changed", "采集期间连接或网页账号已变更，请重新同步。")
        counts = save_bundle_mappings(connection_id, collected["results"])
        result = {
            "count": collected["count"],
            "range_count": collected["range_count"],
            "page_count": collected["page_count"],
            **counts,
        }
        # 同步写入与成功日志一起提交。日志只记录数量和连接，不记录网页凭据。
        if operator is not None:
            create_operation_log(
                operator=operator, module="overseas_warehouse",
                action=f"overseas_warehouse_connections.{SYNC_BUNDLES_ACTION}", action_name=SYNC_BUNDLES_ACTION_NAME,
                target_type="overseas_warehouse_connection", target_id=current.pk, target_name=current.name,
                changes=result, audit_context=audit_context,
            )
    return result
