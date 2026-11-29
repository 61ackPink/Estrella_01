"""
-*- coding: utf-8 -*-
@File  : guarded_stock_refresh.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 手动及自动刷新共用的重复保护和操作日志
"""

from datetime import timedelta
import logging
from uuid import uuid4

from django.db import DatabaseError, transaction
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone

from apps.audit.models import OperationLog
from apps.audit.services import create_operation_log
from apps.overseas_warehouse.providers.contracts.errors import ERPConnectionError
from apps.overseas_warehouse.models import InventoryStockSource
from apps.overseas_warehouse.services.warehouse_scope import visible_stock_sources
from apps.inventory.services.stock_refresh import refresh_warehouse_stock


REFRESH_WINDOW = timedelta(minutes=15)
REFRESH_COOLDOWN = timedelta(seconds=30)
REFRESH_BUSY_CODES = frozenset({
    "inventory_stock_refresh_in_progress",
    "inventory_stock_refresh_cooldown",
})
logger = logging.getLogger(__name__)


@transaction.atomic
def _claim_source(source_id, token):
    source = get_object_or_404(InventoryStockSource.objects.select_for_update(), pk=source_id)
    if not visible_stock_sources().filter(pk=source_id).exists():
        raise Http404("仓库来源不存在。")
    now = timezone.now()
    if source.refresh_blocked_until and source.refresh_blocked_until > now:
        if source.refresh_token:
            raise ERPConnectionError(
                "inventory_stock_refresh_in_progress", "该仓库正在刷新，请稍后再试。", status_code=409,
            )
        raise ERPConnectionError(
            "inventory_stock_refresh_cooldown", "该仓库刚完成刷新请求，请稍后再试。", status_code=429,
        )

    # 先提交刷新标记。等待 ERP 时不用一直锁住数据库，也能挡住别的进程重复刷新。
    source.refresh_token = token
    source.refresh_blocked_until = now + REFRESH_WINDOW
    source.save(update_fields=["refresh_token", "refresh_blocked_until"])
    return source


def refresh_stock_manually(*, source_id, operator, audit_context):
    return _refresh_with_guard(
        source_id=source_id, operator=operator, audit_context=audit_context,
        action="inventory_stock.refresh", action_name="手动刷新仓库库存",
    )


def refresh_stock_automatically(*, source_id):
    return _refresh_with_guard(
        source_id=source_id, operator=None, audit_context=None,
        action="inventory_stock.auto_refresh", action_name="自动刷新仓库库存",
    )


def _refresh_with_guard(*, source_id, operator, audit_context, action, action_name):
    token = uuid4()
    source = _claim_source(source_id, token)
    log = {
        "operator": operator, "module": "inventory", "action": action,
        "action_name": action_name, "target_type": "inventory_stock_source",
        "target_id": source.pk, "target_name": source.warehouse_code,
        "audit_context": audit_context,
    }

    def record_result(current, result):
        # 旧请求耗时太久时，即使 ERP 最终返回，也不能覆盖下一次刷新。
        if current.refresh_token != token or current.refresh_blocked_until <= timezone.now():
            raise ERPConnectionError(
                "inventory_stock_refresh_expired", "本次刷新已超时，请重新刷新。", status_code=409,
            )
        changes = {"snapshot_id": result.snapshot.pk, "is_stale": result.is_stale}
        if result.is_stale:
            create_operation_log(
                **log, changes=changes, result=OperationLog.Result.FAILED,
                failure_code=result.failure_code, failure_message="已返回同一范围的旧快照。",
            )
        else:
            create_operation_log(**log, changes=changes)

    try:
        return refresh_warehouse_stock(source_id, on_complete=record_result)
    except ERPConnectionError as error:
        create_operation_log(
            **log, result=OperationLog.Result.FAILED,
            failure_code=error.code, failure_message=str(error),
        )
        raise
    finally:
        # 只清自己的标记，免得误清已经开始的新请求。进程意外退出时，标记会自行过期。
        try:
            InventoryStockSource.objects.filter(pk=source_id, refresh_token=token).update(
                refresh_token=None, refresh_blocked_until=timezone.now() + REFRESH_COOLDOWN,
            )
        except DatabaseError:
            logger.exception("仓库刷新标记未能清理，将等待自动过期。source_id=%s", source_id)
