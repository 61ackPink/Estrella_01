"""
-*- coding: utf-8 -*-
@File  : apps.py
@Author: 61ackPink
@Time  : 2026/10/22
@Desc  : RBAC 权限模块配置
"""

from django.apps import AppConfig


class RbacConfig(AppConfig):
    """RBAC 权限模块的 Django App 配置。"""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.rbac"
    verbose_name = "权限管理"