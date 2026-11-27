"""
-*- coding: utf-8 -*-
@File  : apps.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 库存模块配置
"""

from django.apps import AppConfig


class InventoryConfig(AppConfig):
    """库存模块配置。"""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.inventory"
    verbose_name = "库存管理"
