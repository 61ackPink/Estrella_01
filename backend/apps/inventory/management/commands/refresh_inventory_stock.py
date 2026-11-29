"""
-*- coding: utf-8 -*-
@File  : refresh_inventory_stock.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 供定时任务调用的库存刷新命令
"""

from django.core.management.base import BaseCommand, CommandError
from django.http import Http404

from apps.overseas_warehouse.providers.contracts.errors import ERPConnectionError
from apps.inventory.services.guarded_stock_refresh import (
    REFRESH_BUSY_CODES,
    refresh_stock_automatically,
)
from apps.overseas_warehouse.services.warehouse_scope import visible_stock_sources


MAX_SOURCES = 20


class Command(BaseCommand):
    help = "刷新明确指定的仓库库存，可供部署定时任务调用。"

    def add_arguments(self, parser):
        parser.add_argument(
            "--source-id", action="append", type=int, required=True,
            help="仓库来源编号。可重复传入，单次最多 20 个不同编号。",
        )
        parser.add_argument("--dry-run", action="store_true", help="只核对已登记的来源是否启用。")

    def handle(self, *args, **options):
        source_ids = list(dict.fromkeys(options["source_id"]))
        if not source_ids or len(source_ids) > MAX_SOURCES or min(source_ids) < 1:
            raise CommandError(f"请指定 1 至 {MAX_SOURCES} 个有效的仓库来源编号。")

        if options["dry_run"]:
            self._show_sources(source_ids)
            return

        saved = 0
        fallback = 0
        failed = 0
        skipped = 0
        for source_id in source_ids:
            try:
                result = refresh_stock_automatically(source_id=source_id)
            except Http404:
                self.stderr.write(f"来源 {source_id} 无法刷新：来源不存在或已停用。")
                failed += 1
                continue
            except ERPConnectionError as error:
                if error.code in REFRESH_BUSY_CODES:
                    self.stdout.write(f"来源 {source_id} 跳过：{error.code}。")
                    skipped += 1
                else:
                    self.stderr.write(f"来源 {source_id} 刷新失败：{error.code}。")
                    failed += 1
                continue

            if result.is_stale:
                self.stderr.write(f"来源 {source_id} 回退快照 {result.snapshot.pk}：{result.failure_code}。")
                fallback += 1
            else:
                self.stdout.write(f"来源 {source_id} 已保存快照 {result.snapshot.pk}。")
                saved += 1

        summary = f"库存刷新结束，成功 {saved}，回退 {fallback}，失败 {failed}，跳过 {skipped}。"
        # 回退数据可以继续查，但此次没有刷新成功，定时任务应能从退出码发现异常。
        if fallback or failed:
            raise CommandError(summary)
        self.stdout.write(summary)

    def _show_sources(self, source_ids):
        visible = set(visible_stock_sources().filter(pk__in=source_ids).values_list("pk", flat=True))
        for source_id in source_ids:
            state = "来源已启用" if source_id in visible else "不存在或未启用"
            self.stdout.write(f"来源 {source_id}：{state}。")
        if len(visible) != len(source_ids):
            raise CommandError("部分来源不可刷新。")
