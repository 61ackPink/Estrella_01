"""
-*- coding: utf-8 -*-
@File  : apps.py
@Author: 61ackPink
@Time : 2026/12/3 15:52
@Desc : 海外仓接入模块配置
"""

from django.apps import AppConfig

class WarehouseConfig(AppConfig):
    """
    海外仓接入模块配置
    """
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.warehouse"
    verbose_name = "海外仓接入"