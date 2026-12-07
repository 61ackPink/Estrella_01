"""
-*- coding: utf-8 -*-
@File  : connection.py
@Author: 61ackPink
@Time : 2026/12/7 17:36
@Desc : 第三方连接模型
"""
from django.db import models

class IntegrationConnection(models.Model):
    """保存一个第三方账号的连接配置。"""

    class Provider(models.TextChoices):
        YC = "yc", "元仓"

    name = models.CharField("连接名称", max_length=100)
    provider_code = models.CharField(
        "服务商编码",
        max_length=32,
        choices=Provider.choices,
    )
    credential_ciphertext = models.TextField("凭据密文", editable=False)
    is_active = models.BooleanField("是否启用", default=True)

    class Meta:
        db_table = "integration_connection"
        verbose_name = "第三方连接"
        verbose_name_plural = verbose_name

