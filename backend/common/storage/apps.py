"""
-*- coding: utf-8 -*-
@File  : apps.py
@Author: 61ackPink
@Time  : 2026/11/18
@Desc  : 公共文件存储应用配置
"""

from django.apps import AppConfig


class StorageConfig(AppConfig):
    """注册跨业务的文件清理补偿记录。"""

    default_auto_field = "django.db.models.BigAutoField"
    name = "common.storage"
    verbose_name = "公共文件存储"
