"""
-*- coding: utf-8 -*-
@File  : refresh_schedule.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 保存仓库自动刷新计划和执行状态
"""

from django.db import models


class InventoryRefreshSchedule(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "等待执行"
        RUNNING = "running", "正在刷新"
        SUCCESS = "success", "已刷新"
        FALLBACK = "fallback", "已回退"
        FAILED = "failed", "刷新失败"
        DEFERRED = "deferred", "延后执行"

    source = models.OneToOneField(
        "inventory.InventoryStockSource", on_delete=models.CASCADE, related_name="refresh_schedule",
        verbose_name="仓库来源",
    )
    is_enabled = models.BooleanField("启用定时刷新", default=False)
    interval_minutes = models.PositiveSmallIntegerField("刷新间隔（分钟）", default=60)
    next_run_at = models.DateTimeField("下次运行时间", null=True, default=None)
    run_token = models.UUIDField("执行标记", null=True, default=None, editable=False)
    retry_count = models.PositiveSmallIntegerField("已安排重试次数", default=0)
    last_status = models.CharField("最近状态", max_length=16, choices=Status.choices, default=Status.PENDING)
    last_started_at = models.DateTimeField("最近开始时间", null=True, default=None)
    last_finished_at = models.DateTimeField("最近完成时间", null=True, default=None)
    last_failure_code = models.CharField("最近失败原因", max_length=64, blank=True, default="")

    class Meta:
        db_table = "inventory_refresh_schedule"
        verbose_name = "库存刷新计划"
        verbose_name_plural = verbose_name
        indexes = [models.Index(fields=["is_enabled", "next_run_at"], name="inv_refresh_schedule_due_idx")]
