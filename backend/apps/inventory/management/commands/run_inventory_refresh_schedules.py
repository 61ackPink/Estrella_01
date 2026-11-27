"""
-*- coding: utf-8 -*-
@File  : run_inventory_refresh_schedules.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 领取并执行到期的库存刷新计划
"""

from collections import Counter

from django.core.management.base import BaseCommand, CommandError

from apps.inventory.models import InventoryRefreshSchedule
from apps.inventory.services.refresh_schedule import due_schedules, run_refresh_schedule


class Command(BaseCommand):
    help = "执行到期的库存刷新计划，由部署定时任务每分钟调用。"

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=20, help="本轮最多处理的计划数，范围 1 至 100。")
        parser.add_argument("--dry-run", action="store_true", help="只列出本轮到期的仓库来源编号。")

    def handle(self, *args, **options):
        limit = options["limit"]
        if not 1 <= limit <= 100:
            raise CommandError("--limit 必须在 1 至 100 之间。")

        due = list(due_schedules().values_list("pk", "source_id")[:limit])
        if options["dry_run"]:
            self.stdout.write(f"到期来源：{', '.join(str(source) for _, source in due) or '无'}。")
            return

        counts = Counter(run_refresh_schedule(schedule_id) for schedule_id, _ in due)
        statuses = InventoryRefreshSchedule.Status
        summary = (
            f"库存计划执行结束，成功 {counts[statuses.SUCCESS]}，"
            f"回退 {counts[statuses.FALLBACK]}，失败 {counts[statuses.FAILED]}，"
            f"延后 {counts[statuses.DEFERRED]}，跳过 {counts[None]}。"
        )
        if counts[statuses.FAILED] or counts[statuses.FALLBACK]:
            raise CommandError(summary)
        self.stdout.write(summary)
