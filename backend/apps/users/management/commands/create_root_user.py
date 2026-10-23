"""
-*- coding: utf-8 -*-
@File  : create_root_user.py
@Author: 61ackPink
@Time  : 2026/10/23
@Desc  : 创建根管理员
"""

from getpass import getpass

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from apps.users.models import User


class Command(BaseCommand):
    """创建项目的根管理员。"""

    help = "创建Estrella根管理员"

    def handle(self, *args, **options):
        """读取用户输入并创建根管理员。"""
        username = input("用户名：").strip()
        nickname = input("昵称：").strip()
        email = input("邮箱（可以不填）：").strip().lower() or None
        password = getpass("密码：")
        confirm_password = getpass("再次输入密码：")

        if password != confirm_password:
            raise CommandError("两次输入的密码不一致。")

        if User.objects.filter(username=username).exists():
            raise CommandError("这个用户名已经存在。")

        if email and User.objects.filter(email=email).exists():
            raise CommandError("这个邮箱已经存在。")

        user = User(
            username=username,
            nickname=nickname,
            email=email,
            status=User.Status.ACTIVE,
            is_root=True,
        )

        try:
            validate_password(password, user=user)
            user.set_password(password)
            user.full_clean()
        except ValidationError as exc:
            raise CommandError(
                "；".join(exc.messages)
            ) from exc

        user.save()

        self.stdout.write(
            self.style.SUCCESS(
                f"根管理员 {user.username} 创建成功。"
            )
        )