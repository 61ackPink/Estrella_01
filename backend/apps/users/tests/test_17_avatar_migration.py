"""
-*- coding: utf-8 -*-
@File  : test_17_avatar_migration.py
@Author: 61ackPink
@Time  : 2026/11/17
@Desc  : 本地头像迁移命令测试
"""

from io import StringIO
from tempfile import TemporaryDirectory

from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage, storages
from django.core.management import call_command
from django.test import TestCase, override_settings

from apps.users.models import User


class AvatarMigrationCommandTests(TestCase):
    """本地头像迁移到逻辑公共存储。"""

    def setUp(self):
        """为每项测试创建独立的源和目标目录。"""
        self.source_directory = TemporaryDirectory()
        self.destination_directory = TemporaryDirectory()
        self.settings_override = override_settings(
            MEDIA_ROOT=self.source_directory.name,
            STORAGES={
                "default": {
                    "BACKEND": (
                        "django.core.files.storage.FileSystemStorage"
                    ),
                    "OPTIONS": {
                        "location": self.destination_directory.name,
                        "base_url": "/test-media/",
                    },
                },
                "public_media": {
                    "BACKEND": (
                        "django.core.files.storage.FileSystemStorage"
                    ),
                    "OPTIONS": {
                        "location": self.destination_directory.name,
                        "base_url": "/test-media/",
                    },
                },
            },
        )
        self.settings_override.enable()
        self.source_storage = FileSystemStorage(
            location=self.source_directory.name,
        )

    def tearDown(self):
        """恢复设置并清理测试文件。"""
        self.settings_override.disable()
        self.source_directory.cleanup()
        self.destination_directory.cleanup()

    def create_user_with_local_avatar(self, object_name):
        """创建只在本地源目录存在头像的用户。"""
        user = User.objects.create(
            username=f"Avatar{User.objects.count()}",
            nickname="头像迁移用户",
            avatar=object_name,
            status=User.Status.ACTIVE,
        )
        self.source_storage.save(
            object_name,
            ContentFile(b"avatar-content"),
        )

        return user

    def test_command_migrates_avatar_and_can_repeat(self):
        """命令保留对象键并且重复执行时跳过已存在文件。"""
        object_name = "users/avatars/migrate.png"
        self.create_user_with_local_avatar(object_name)
        first_output = StringIO()
        second_output = StringIO()

        call_command(
            "migrate_avatars_to_public_storage",
            stdout=first_output,
        )
        call_command(
            "migrate_avatars_to_public_storage",
            stdout=second_output,
        )

        destination = storages["public_media"]
        self.assertTrue(destination.exists(object_name))
        self.assertIn("迁移 1", first_output.getvalue())
        self.assertIn("已存在 1", second_output.getvalue())

    def test_dry_run_does_not_write_destination(self):
        """只检查模式不会向目标存储写入文件。"""
        object_name = "users/avatars/dry-run.png"
        self.create_user_with_local_avatar(object_name)
        output = StringIO()

        call_command(
            "migrate_avatars_to_public_storage",
            "--dry-run",
            stdout=output,
        )

        self.assertFalse(
            storages["public_media"].exists(object_name)
        )
        self.assertIn("计划迁移 1", output.getvalue())
