"""
-*- coding: utf-8 -*-
@File  : apps.py
@Author: 61ackPink
@Time  : 2026/11/09
@Desc  : 仪表盘应用配置
"""

from django.apps import AppConfig


class DashboardConfig(AppConfig):
    """仪表盘应用配置。"""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.dashboard"
    verbose_name = "仪表盘"
