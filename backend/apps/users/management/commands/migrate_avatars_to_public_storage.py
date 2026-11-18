"""
-*- coding: utf-8 -*-
@File  : migrate_avatars_to_public_storage.py
@Author: 61ackPink
@Time  : 2026/11/17
@Desc  : 把本地用户头像迁移到公共图片存储
"""

from pathlib import PurePosixPath

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.core.management.base import BaseCommand, CommandError

from apps.users.models import User
from common.storage import (
    PUBLIC_MEDIA_STORAGE_ALIAS,
    delete_storage_object_safely,
    get_public_media_storage,
)


class Command(BaseCommand):
    """幂等迁移数据库中仍有引用的本地头像。"""

    help = "把 backend/media 中的用户头像迁移到 public_media。"

    def add_arguments(self, parser):
        """增加只检查不写入的参数。"""
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="只检查待迁移文件，不向目标存储写入。",
        )

    def handle(self, *args, **options):
        """迁移头像并输出可核对的统计结果。"""
        dry_run = options["dry_run"]
        source_storage = FileSystemStorage(
            location=settings.MEDIA_ROOT,
            base_url=settings.MEDIA_URL,
        )
        destination_storage = get_public_media_storage()
        counts = {
            "migrated": 0,
            "planned": 0,
            "skipped": 0,
            "missing": 0,
            "failed": 0,
        }

        users = User.objects.exclude(
            avatar="",
        ).only(
            "id",
            "avatar",
        ).order_by("id")

        for user in users.iterator():
            object_name = user.avatar.name.replace("\\", "/")

            if not self._is_safe_object_name(object_name):
                counts["failed"] += 1
                self.stderr.write(
                    f"用户 {user.pk} 的头像路径不合法：{object_name}"
                )
                continue

            try:
                if destination_storage.exists(object_name):
                    counts["skipped"] += 1
                    continue

                if not source_storage.exists(object_name):
                    counts["missing"] += 1
                    self.stderr.write(
                        f"用户 {user.pk} 的本地头像不存在：{object_name}"
                    )
                    continue

                if dry_run:
                    counts["planned"] += 1
                    continue

                with source_storage.open(object_name, "rb") as source_file:
                    saved_name = destination_storage.save(
                        object_name,
                        source_file,
                    )

                if saved_name != object_name:
                    delete_storage_object_safely(
                        PUBLIC_MEDIA_STORAGE_ALIAS,
                        saved_name,
                    )
                    counts["failed"] += 1
                    self.stderr.write(
                        "目标存储没有保留原对象键："
                        f"{object_name} -> {saved_name}"
                    )
                    continue

                counts["migrated"] += 1
            except Exception as exc:
                counts["failed"] += 1
                self.stderr.write(
                    f"用户 {user.pk} 的头像迁移失败：{exc}"
                )

        summary = (
            f"头像迁移检查完成：迁移 {counts['migrated']}，"
            f"计划迁移 {counts['planned']}，"
            f"已存在 {counts['skipped']}，"
            f"本地缺失 {counts['missing']}，"
            f"失败 {counts['failed']}。"
        )

        if counts["missing"] or counts["failed"]:
            raise CommandError(summary)

        self.stdout.write(self.style.SUCCESS(summary))

    @staticmethod
    def _is_safe_object_name(object_name):
        """拒绝绝对路径和跳出媒体目录的对象键。"""
        path = PurePosixPath(object_name)

        return bool(
            object_name
            and not path.is_absolute()
            and ".." not in path.parts
        )
