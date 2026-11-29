"""
-*- coding: utf-8 -*-
@File  : site.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 海外仓国家站点模型
"""

from django.db import models

from apps.overseas_warehouse.models.provider import InventoryProvider
from apps.overseas_warehouse.models.validators import code_validator, country_code_validator


class InventorySite(models.Model):
    """服务商下的平台站点，站点编码独立于 ERP 标识。"""

    provider = models.ForeignKey(
        InventoryProvider,
        verbose_name="所属服务商",
        on_delete=models.PROTECT,
        related_name="sites",
    )
    code = models.CharField(
        "站点编码",
        max_length=50,
        validators=[code_validator],
    )
    name = models.CharField("站点名称", max_length=100)
    country_code = models.CharField(
        "国家代码",
        max_length=2,
        validators=[country_code_validator],
    )
    is_active = models.BooleanField("启用状态", default=True)
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        # 文件归海外仓，Django 仍用原登记，现有表和外键可以接着用。
        app_label = "inventory"
        db_table = "inventory_site"
        ordering = ["provider_id", "code"]
        verbose_name = "海外仓国家站点"
        verbose_name_plural = verbose_name
        constraints = [
            models.UniqueConstraint(
                fields=["provider", "code"],
                name="inventory_site_provider_code_uniq",
            ),
        ]

    def __str__(self):
        return self.name
