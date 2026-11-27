"""
-*- coding: utf-8 -*-
@File  : backfill_image_asset_thumbnails.py
@Author: 61ackPink
@Time  : 2026/11/23
@Desc  : 幂等回填历史图片资源 WebP 缩略图
"""

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q

from apps.assets.exceptions import ImageAssetManageError
from apps.assets.models import ImageAsset
from apps.assets.services import backfill_image_asset_thumbnail


class Command(BaseCommand):
    """为仍缺少缩略图的历史图片资源执行可限量回填。"""

    help = "为历史 ImageAsset 幂等生成 WebP 缩略图。"

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="只统计本次会处理的记录，不读取或写入图片文件。",
        )
        parser.add_argument(
            "--limit",
            type=int,
            default=None,
            help="最多处理的缺失缩略图记录数，必须是正整数。",
        )

    def handle(self, *args, **options):
        limit = options["limit"]
        if limit is not None and limit <= 0:
            raise CommandError("--limit 必须是正整数。")

        queryset = ImageAsset.objects.filter(
            Q(thumbnail__isnull=True) | Q(thumbnail="")
        ).order_by("id")
        if limit is not None:
            queryset = queryset[:limit]

        image_asset_ids = list(
            queryset.values_list("id", flat=True)
        )
        if options["dry_run"]:
            self.stdout.write(
                self.style.SUCCESS(
                    "dry-run 完成："
                    f"本次将处理 {len(image_asset_ids)} 张历史图片。"
                )
            )
            return

        created_count = 0
        skipped_count = 0
        failed_count = 0

        for image_asset_id in image_asset_ids:
            try:
                created = backfill_image_asset_thumbnail(
                    image_asset_id=image_asset_id,
                )
            except ImageAssetManageError as exc:
                failed_count += 1
                self.stderr.write(
                    f"图片 {image_asset_id} 回填失败：{exc.code}。"
                )
            except Exception:
                failed_count += 1
                self.stderr.write(
                    f"图片 {image_asset_id} 回填失败："
                    "image_thumbnail_backfill_failed。"
                )
            else:
                if created:
                    created_count += 1
                else:
                    skipped_count += 1

        summary = (
            f"缩略图回填完成：成功 {created_count}，"
            f"跳过 {skipped_count}，失败 {failed_count}。"
        )
        if failed_count:
            raise CommandError(summary)

        self.stdout.write(self.style.SUCCESS(summary))
