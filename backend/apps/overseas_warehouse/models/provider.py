"""
-*- coding: utf-8 -*-
@File  : provider.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 海外仓服务商模型
"""

from django.db import models

from apps.overseas_warehouse.models.validators import code_validator


class InventoryProvider(models.Model):
    """平台维护的海外仓服务商。"""

    code = models.CharField(
        "服务商编码",
        max_length=50,
        unique=True,
        validators=[code_validator],
    )
    name = models.CharField("服务商名称", max_length=100)
    is_active = models.BooleanField("启用状态", default=True)
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        # 文件归海外仓，Django 仍用原登记，现有表和外键可以接着用。
        app_label = "inventory"
        db_table = "inventory_provider"
        ordering = ["code"]
        verbose_name = "海外仓服务商"
        verbose_name_plural = verbose_name

    def __str__(self):
        return self.name
