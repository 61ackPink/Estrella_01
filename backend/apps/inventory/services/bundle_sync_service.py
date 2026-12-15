"""
-*- coding: utf-8 -*-
@File  : bundle_sync_service.py
@Author: 61ackPink
@Time : 2026/12/12 17:50
@Desc : 按第三方连接采集组合关系并同步到本地
"""

from datetime import date

from django.db import transaction

from apps.audit.models import OperationLog
from apps.integrations.models import IntegrationConnection
from apps.integrations.warehouse.error import BundleQueryError
from apps.integrations.warehouse.query import get_bundles
from apps.inventory.services.bundle_service import save_bundles


class BundleSyncConflictError(Exception):
    """采集期间连接或本地组合已变更，本次结果不能入库。"""


def _last_sync_id(connection_id: int) -> int | None:
    """用同一事务提交的成功日志识别采集期间完成的其他同步，包括空清单。"""
    return (
        OperationLog.objects.filter(
            action="inventory.sync_bundles",
            target_type="integration_connection",
            target_id=str(connection_id),
            result=OperationLog.Result.SUCCESS,
        )
        .order_by("-pk").values_list("pk", flat=True).first()
    )


def sync_bundles(connection_id: int, *, start_date: date, end_date: date, operator=None, audit_context=None, ) -> dict[str, int]:
    """
    采集指定日期范围内的组合关系，读完后统一保存

    Args:
        connection_id: 第三方连接 ID。
        start_date: 采集起始日，包含当天。
        end_date: 采集结束日，包含当天。
        operator: 本次同步的操作人。
        audit_context: 操作日志需要的请求上下文。

    Returns:
        采集总数和新增、更新、未变化的组合条数。
    """

    # 1. 先读完所有日期段和分页，等待元仓响应时不锁数据库。
    previous_sync_id = _last_sync_id(connection_id)
    connection, result = get_bundles(
        connection_id,
        start_date=start_date,
        end_date=end_date,
    )

    rows = result.get("results")
    if not isinstance(rows, list) or type(result.get("count")) is not int or result["count"] != len(rows):
        raise BundleQueryError("bundle_query_failed")

    with transaction.atomic():
        # 2. 采集完成后锁定连接，核对它仍然可以使用。
        current = (
            IntegrationConnection.objects.select_for_update()
            .only("id", "is_active", "provider_code", "credential_ciphertext")
            .filter(pk=connection.pk)
            .first()
        )
        if (
                current is None
                or not current.is_active
                or current.provider_code != connection.provider_code
                or current.credential_ciphertext != connection.credential_ciphertext
        ):
            raise BundleSyncConflictError("连接在组合采集期间已变更，请重新同步。")
        if _last_sync_id(connection_id) != previous_sync_id:
            raise BundleSyncConflictError("采集期间已有其他同步完成，请重新同步。")

        # 3. 保存完整的组合清单，成功日志由 save_bundles() 写入同一事务。
        counts = save_bundles(
            current.pk,
            rows,
            complete_range=(start_date, end_date),
            operator=operator,
            audit_context=audit_context,
        )

    # 4. 返回采集和入库统计。
    return {
        "count": result["count"],
        **counts,
    }
