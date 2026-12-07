"""
-*- coding: utf-8 -*-
@File  : apps.py
@Author: 61ackPink
@Time : 2026/12/3 15:52
@Desc : 第三方数据集成模块
"""

from django.apps import AppConfig

class IntegrationsConfig(AppConfig):
    """
    第三方数据集成模块
    """
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.integrations"
    verbose_name = "数据集成"