"""
-*- coding: utf-8 -*-
@File  : apps.py
@Author: 61ackPink
@Time  : 2026/10/22
@Desc  : 用户模块配置
"""

from django.apps import AppConfig


class UsersConfig(AppConfig):
    """用户模块的 Django App 配置。"""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.users"
    verbose_name = "用户模块"