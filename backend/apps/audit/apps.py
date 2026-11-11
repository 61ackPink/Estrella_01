"""
-*- coding: utf-8 -*-
@File  : apps.py
@Author: 61ackPink
@Time  : 2026/11/11
@Desc  : 操作日志模块配置
"""

from django.apps import AppConfig


class AuditConfig(AppConfig):
    """操作日志模块的 Django App 配置。"""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.audit"
    verbose_name = "操作日志"
