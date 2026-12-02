"""
-*- coding: utf-8 -*-
@File  : web_credential.py
@Author: 61ackPink
@Time  : 2026/12/02
@Desc  : 保存海外仓连接的网页采集凭据
"""

from django.db import models


class WebCredential(models.Model):
    """保存一条海外仓连接的网页采集凭据。"""

    # 一条连接最多一套网页凭据，删除连接时一起清理。
    connection = models.OneToOneField(
        "overseas_warehouse.OverseasWarehouseConnection",
        on_delete=models.CASCADE,
        related_name="web_credential",
        verbose_name="海外仓连接",
    )
    # 保存服务会把用户名和密码一起加密，再写入这个字段。
    credential_ciphertext = models.TextField("网页凭据密文", editable=False)
    credentials_configured_at = models.DateTimeField("凭据配置时间", editable=False)

    class Meta:
        db_table = "data_collectors_web_credential"
        verbose_name = "网页采集凭据"
        verbose_name_plural = verbose_name
        constraints = [
            # 没有凭据时就不建记录，避免把空记录当成已配置。
            models.CheckConstraint(
                condition=~models.Q(credential_ciphertext=""),
                name="collector_web_ciphertext_present",
            ),
        ]
