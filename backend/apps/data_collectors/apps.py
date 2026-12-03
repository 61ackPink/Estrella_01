"""
-*- coding: utf-8 -*-
@File  : apps.py
@Author: 61ackPink
@Time  : 2026/12/02
@Desc  : 注册数据采集模块
"""

from django.apps import AppConfig


class DataCollectorsConfig(AppConfig):
    """管理网页采集凭据和后续的采集任务。"""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.data_collectors"
    verbose_name = "数据采集"
