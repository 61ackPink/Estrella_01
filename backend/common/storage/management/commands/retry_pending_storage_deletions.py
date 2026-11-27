"""
-*- coding: utf-8 -*-
@File  : retry_pending_storage_deletions.py
@Author: 61ackPink
@Time  : 2026/11/18
@Desc  : 重试删除失败的存储对象
"""

from django.core.management.base import BaseCommand, CommandError

from common.storage import (
    PendingStorageDeletion,
    delete_storage_object_safely,
    retry_pending_storage_deletion,
)


class Command(BaseCommand):
    """重复执行安全的待清理对象删除。"""

    help = "重试待清理的文件；也可指定逻辑存储名和对象键直接重试。"

    def add_arguments(self, parser):
        """增加批量上限和任务登记失败后的直接重试参数。"""
        parser.add_argument(
            "--limit",
            type=int,
            default=100,
            help="本次最多处理多少条待清理记录，默认 100。",
        )
        parser.add_argument(
            "--storage-alias",
            help="直接重试时使用的 Django 逻辑存储名称。",
        )
        parser.add_argument(
            "--object-name",
            help="直接重试时使用的稳定对象键。",
        )

    def handle(self, *args, **options):
        """执行直接重试或按创建顺序批量处理待清理记录。"""
        storage_alias = options["storage_alias"]
        object_name = options["object_name"]
        if bool(storage_alias) != bool(object_name):
            raise CommandError(
                "--storage-alias 和 --object-name 必须同时提供。"
            )

        if storage_alias and object_name:
            if not delete_storage_object_safely(
                storage_alias,
                object_name,
            ):
                raise CommandError("指定的存储对象删除失败，已尝试登记重试。")

            self.stdout.write(self.style.SUCCESS("指定的存储对象已清理。"))
            return

        limit = options["limit"]
        if limit <= 0:
            raise CommandError("--limit 必须大于 0。")

        pending_deletions = list(
            PendingStorageDeletion.objects.order_by(
                "created_at",
                "id",
            )[:limit]
        )
        succeeded = 0
        failed = 0

        for pending_deletion in pending_deletions:
            if retry_pending_storage_deletion(pending_deletion):
                succeeded += 1
            else:
                failed += 1

        summary = (
            f"文件清理重试完成：成功 {succeeded}，"
            f"失败 {failed}，本次处理 {len(pending_deletions)}。"
        )
        if failed:
            raise CommandError(summary)

        self.stdout.write(self.style.SUCCESS(summary))
