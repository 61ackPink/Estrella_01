"""
-*- coding: utf-8 -*-
@File  : bundle_sync_service.py
@Author: 61ackPink
@Time : 2026/12/12 17:50
@Desc : 按第三方连接采集组合关系并同步到本地
"""

from datetime import date, timedelta

from django.db import transaction

from apps.audit.models import OperationLog
from apps.integrations.models import IntegrationConnection
from apps.integrations.warehouse.error import BundleQueryError
from apps.integrations.warehouse.query import get_bundles
from apps.inventory.services.bundle_service import save_bundles


# 按创建日期回溯，重新核对最近创建的组合。
BUNDLE_SYNC_LOOKBACK_DAYS = 7


class BundleSyncConflictError(Exception):
    """采集期间连接或本地组合已变更，本次结果不能入库。"""


def _successful_sync_logs(connection_id: int):
    """按日志编号倒序查询当前连接的组合同步成功记录。"""
    return OperationLog.objects.filter(
        action="inventory.sync_bundles",
        target_type="integration_connection",
        target_id=str(connection_id),
        result=OperationLog.Result.SUCCESS,
    ).order_by("-pk")


def _last_sync_id(connection_id: int) -> int | None:
    """用同一事务提交的成功日志识别采集期间完成的其他同步，包括空清单。"""
    return _successful_sync_logs(connection_id).values_list("pk", flat=True).first()


def _get_last_sync_date(connection_id: int) -> date | None:
    """获取上次成功同步覆盖的结束日期，缺少有效日期时返回 None。"""
    changes = _successful_sync_logs(connection_id).values_list("changes", flat=True).first()
    if not isinstance(changes, dict):
        return None

    # 旧日志只记录同步数量，不能用日志创建时间代替采集结束日期。
    end_date = changes.get("end_date")
    if not isinstance(end_date, str):
        return None

    try:
        return date.fromisoformat(end_date)
    except ValueError:
        return None


def _get_sync_range(connection_id: int, *, start_date: date, end_date: date) -> tuple[date, date]:
    """
    根据上次成功同步的结束日期，计算本次采集范围。

    Args:
        connection_id: 第三方连接 ID。
        start_date: 全量同步的起始日期。
        end_date: 本次同步的结束日期。

    Returns:
        实际采集的起止日期，包含首尾两天。
    """
    if end_date < start_date:
        raise ValueError("组合同步结束日期不能早于起始日期。")

    # 1. 首次同步、旧日志缺少日期或日期超出范围时，按全量范围采集。
    last_date = _get_last_sync_date(connection_id)
    if last_date is None or not start_date <= last_date <= end_date:
        return start_date, end_date

    # 2. 从上次采集的结束日往前回溯，不早于全量同步的起始日期。
    range_start = last_date - timedelta(days=BUNDLE_SYNC_LOOKBACK_DAYS)
    return max(start_date, range_start), end_date


def sync_bundles(
        connection_id: int, *, start_date: date, end_date: date, force_full: bool = False,
        operator=None, audit_context=None,
) -> dict[str, int]:
    """
    采集指定日期范围内的组合关系，读完后统一保存

    Args:
        connection_id: 第三方连接 ID。
        start_date: 全量采集起始日，包含当天。
        end_date: 采集结束日，包含当天。
        force_full: 是否强制从全量起始日重新采集。
        operator: 本次同步的操作人。
        audit_context: 操作日志需要的请求上下文。

    Returns:
        采集总数和新增、更新、未变化的组合条数。
    """

    # 1. 先记录日志编号，日期计算和采集期间发生的其他同步都需要检查。
    previous_sync_id = _last_sync_id(connection_id)
    range_start = start_date
    if not force_full:
        range_start, end_date = _get_sync_range(connection_id, start_date=start_date, end_date=end_date)

    # 2. 先读完所有日期段和分页，等待元仓响应时不锁数据库。
    connection, result = get_bundles(
        connection_id,
        start_date=range_start,
        end_date=end_date,
    )

    rows = result.get("results")
    if not isinstance(rows, list) or type(result.get("count")) is not int or result["count"] != len(rows):
        raise BundleQueryError("bundle_query_failed")

    with transaction.atomic():
        # 3. 采集完成后锁定连接，核对它仍然可以使用。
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

        # 4. 只在实际采集范围内检查失效组合，首次同步和回退全量都记录为 full。
        counts = save_bundles(
            current.pk,
            rows,
            complete_range=(range_start, end_date),
            sync_mode="full" if range_start == start_date else "incremental",
            operator=operator,
            audit_context=audit_context,
        )

    # 5. 返回采集和入库统计。
    return {
        "count": result["count"],
        **counts,
    }
