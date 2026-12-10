"""
-*- coding: utf-8 -*-
@File  : apps.py
@Author: 61ackPink
@Time  : 2026/12/01
@Desc  : 库存应用配置
"""

from django.apps import AppConfig


class InventoryConfig(AppConfig):
    """登记库存查询业务。"""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.inventory_old"
    verbose_name = "库存"
