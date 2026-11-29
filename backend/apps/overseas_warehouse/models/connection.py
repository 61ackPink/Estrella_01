"""
-*- coding: utf-8 -*-
@File  : connection.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 海外仓 ERP 连接配置模型
"""

from django.db import models

from apps.overseas_warehouse.models.provider import InventoryProvider
from apps.overseas_warehouse.models.validators import code_validator


class InventoryConnection(models.Model):
    """一个服务商可以配置多个 ERP 账号，每个账号有自己的凭据引用。"""

    class Adapter(models.TextChoices):
        YUANCANG = "yuancang", "元仓"

    provider = models.ForeignKey(
        InventoryProvider,
        verbose_name="所属服务商",
        on_delete=models.PROTECT,
        related_name="connections",
    )
    code = models.CharField("连接编码", max_length=50, validators=[code_validator])
    name = models.CharField("连接名称", max_length=100)
    adapter = models.CharField("ERP 类型", max_length=32, choices=Adapter.choices)
    credential_profile = models.CharField(
        "凭据配置名称", max_length=32, validators=[code_validator],
    )
    is_active = models.BooleanField("启用状态", default=True)
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        # 文件归海外仓，Django 仍用原登记，现有表和外键可以接着用。
        app_label = "inventory"
        db_table = "inventory_connection"
        ordering = ["provider_id", "code"]
        verbose_name = "海外仓 ERP 连接"
        verbose_name_plural = verbose_name
        constraints = [
            models.UniqueConstraint(
                fields=["provider", "code"],
                name="inventory_connection_provider_code_uniq",
            ),
        ]

    def __str__(self):
        return self.name
