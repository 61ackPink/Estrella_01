"""
-*- coding: utf-8 -*-
@File  : operation_log_group.py
@Author: 61ackPink
@Time  : 2026/11/20
@Desc  : 操作日志批次折叠查询
"""

from django.db.models import (
    Case,
    CharField,
    Count,
    Max,
    Min,
    Q,
    Value,
    When,
)
from django.db.models.functions import Cast, Concat

from apps.audit.models import OperationLog


def build_collapsed_operation_log_groups(logs):
    """把筛选后的日志整理为可分页的批次或单项分组。"""
    # 有批次编号的日志使用批次编号分组；没有批次编号的历史日志，
    # 在主键前加 single:，确保每一条日志仍然单独显示。
    logs = logs.annotate(
        grouping_key=Case(
            When(
                batch_id__isnull=False,
                then=Cast("batch_id", output_field=CharField()),
            ),
            default=Concat(
                Value("single:"),
                Cast("id", output_field=CharField()),
            ),
            output_field=CharField(),
        ),
    )

    # 同一个 batch_id 可能被不同用户或不同业务动作误用。
    # 分组时同时带上操作人、模块和动作，避免把不相干的日志合并。
    return (
        logs.values(
            "grouping_key",
            "operator_id_snapshot",
            "module",
            "action",
        )
        .annotate(
            latest_log_id=Max("id"),
            total_count=Count("id"),
            success_count=Count(
                "id",
                filter=Q(result=OperationLog.Result.SUCCESS),
            ),
            failed_count=Count(
                "id",
                filter=Q(result=OperationLog.Result.FAILED),
            ),
            started_at=Min("created_at"),
            finished_at=Max("created_at"),
        )
        .order_by("-finished_at", "-latest_log_id")
    )
