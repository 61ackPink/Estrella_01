"""
-*- coding: utf-8 -*-
@File  : apps.py
@Author: 61ackPink
@Time  : 2026/11/17
@Desc  : 图片资源模块配置
"""

from django.apps import AppConfig


class AssetsConfig(AppConfig):
    """图片资源模块配置。"""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.assets"
    verbose_name = "图片资源"
