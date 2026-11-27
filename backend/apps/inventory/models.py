"""
-*- coding: utf-8 -*-
@File  : models.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 海外仓服务商和国家站点模型
"""

from django.core.validators import RegexValidator
from django.db import models


code_validator = RegexValidator(
    regex=r"\A[a-z][a-z0-9_]*\Z",
    message="编码必须以小写字母开头，且只包含小写字母、数字和下划线。",
)
country_code_validator = RegexValidator(
    regex=r"\A[A-Z]{2}\Z",
    message="国家代码必须是两个大写英文字母。",
)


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
        db_table = "inventory_provider"
        ordering = ["code"]
        verbose_name = "海外仓服务商"
        verbose_name_plural = verbose_name

    def __str__(self):
        return self.name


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
