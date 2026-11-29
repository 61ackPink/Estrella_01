"""
-*- coding: utf-8 -*-
@File  : refresh_schedule.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 修改仓库计划并执行已到期的刷新
"""

from datetime import timedelta
from uuid import uuid4

from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone

from apps.audit.services import create_operation_log
from apps.overseas_warehouse.providers.contracts.errors import ERPConnectionError
from apps.inventory.models import InventoryRefreshSchedule
from apps.overseas_warehouse.models import InventoryStockSource
from apps.inventory.services.guarded_stock_refresh import REFRESH_BUSY_CODES, REFRESH_WINDOW, refresh_stock_automatically
from apps.overseas_warehouse.services.warehouse_scope import visible_stock_sources


Status = InventoryRefreshSchedule.Status
RETRY_DELAYS = (2, 5, 15)
RETRYABLE_CODES = frozenset({
    "erp_timeout", "erp_unreachable", "erp_request_failed", "erp_stock_rate_limited",
    "erp_stock_query_failed", "erp_stock_incomplete", "inventory_stock_refresh_expired",
})


@transaction.atomic
def update_refresh_schedule(*, source_id, settings, operator, audit_context):
    source = get_object_or_404(InventoryStockSource.objects.select_for_update(), pk=source_id)
    schedule, _ = InventoryRefreshSchedule.objects.select_for_update().get_or_create(source=source)
    changes = {}
    for field, value in settings.items():
        previous = getattr(schedule, field)
        if previous != value:
            changes[field] = {"before": previous, "after": value}
            setattr(schedule, field, value)
    if not changes:
        return schedule

    # 改计划后让旧任务保留自己的刷新日志，但旧任务不能再改新计划的时间。
    schedule.run_token = None
    schedule.retry_count = 0
    schedule.last_status = Status.PENDING
    schedule.last_failure_code = ""
    schedule.next_run_at = timezone.now() if schedule.is_enabled else None
    schedule.save(update_fields=[
        *changes, "run_token", "retry_count", "last_status", "last_failure_code", "next_run_at",
    ])
    create_operation_log(
        operator=operator, module="inventory", action="inventory_stock.schedule_update",
        action_name="修改库存刷新计划", target_type="inventory_stock_source",
        target_id=source.pk, target_name=source.warehouse_code,
        changes=changes, audit_context=audit_context,
    )
    return schedule


def due_schedules():
    # 停用的连接或站点先从待执行列表排除，恢复启用后可继续执行已有计划。
    visible_ids = visible_stock_sources().order_by().values("pk")
    return InventoryRefreshSchedule.objects.filter(
        is_enabled=True, next_run_at__lte=timezone.now(), source_id__in=visible_ids,
    ).order_by("next_run_at", "pk")


@transaction.atomic
def _claim_schedule(schedule_id):
    schedule = InventoryRefreshSchedule.objects.select_for_update().filter(pk=schedule_id).first()
    now = timezone.now()
    if schedule is None or not schedule.is_enabled or schedule.next_run_at is None or schedule.next_run_at > now:
        return None

    # 领取后先提交，等待 ERP 时不锁数据库。执行进程中断后，计划会重新到期。
    schedule.run_token = uuid4()
    schedule.next_run_at = now + REFRESH_WINDOW
    schedule.last_started_at = now
    schedule.last_status = Status.RUNNING
    schedule.save(update_fields=["run_token", "next_run_at", "last_started_at", "last_status"])
    return schedule


def run_refresh_schedule(schedule_id):
    schedule = _claim_schedule(schedule_id)
    if schedule is None:
        return None

    try:
        result = refresh_stock_automatically(source_id=schedule.source_id)
    except Http404:
        status, failure_code = Status.FAILED, "inventory_stock_source_unavailable"
    except ERPConnectionError as error:
        status = Status.DEFERRED if error.code in REFRESH_BUSY_CODES else Status.FAILED
        failure_code = error.code
    else:
        status = Status.FALLBACK if result.is_stale else Status.SUCCESS
        failure_code = result.failure_code or ""

    retries = schedule.retry_count
    interval = schedule.interval_minutes
    if status == Status.DEFERRED:
        interval = 1
    elif failure_code in RETRYABLE_CODES and retries < len(RETRY_DELAYS):
        interval = RETRY_DELAYS[retries]
        retries += 1
    else:
        retries = 0

    finished_at = timezone.now()
    InventoryRefreshSchedule.objects.filter(pk=schedule.pk, run_token=schedule.run_token).update(
        run_token=None, next_run_at=finished_at + timedelta(minutes=interval),
        last_finished_at=finished_at, last_status=status,
        last_failure_code=failure_code, retry_count=retries,
    )
    return status
