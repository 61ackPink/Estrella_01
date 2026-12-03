"""
-*- coding: utf-8 -*-
@File  : apps.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 海外仓接入模块配置
"""

from django.apps import AppConfig


class OverseasWarehouseConfig(AppConfig):
    """海外仓接入模块配置。"""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.overseas_warehouse"
    verbose_name = "海外仓接入"
