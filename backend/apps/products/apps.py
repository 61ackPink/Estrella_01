"""
-*- coding: utf-8 -*-
@File  : apps.py
@Author: 61ackPink
@Time  : 2026/11/20
@Desc  : 商品模块配置
"""

from django.apps import AppConfig


class ProductsConfig(AppConfig):
    """商品主数据模块配置。"""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.products"
    verbose_name = "商品管理"
