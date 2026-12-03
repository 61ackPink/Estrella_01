"""
-*- coding: utf-8 -*-
@File  : connection.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 保存海外仓账号的连接信息和凭据密文
"""

from django.db import models


class OverseasWarehouseConnection(models.Model):
    """一条连接对应一个海外仓账号，同一个服务商可以接多个账号。"""

    class Provider(models.TextChoices):
        YUANCANG = "yc", "元仓"

    # 这个编码决定由哪个服务商处理凭据。后续编辑接口只能修改连接信息，
    # 不能更换服务商。接新的服务商时在这里加固定选项。
    provider_code = models.CharField(
        "服务商",
        max_length=32,
        choices=Provider.choices,
    )
    name = models.CharField("连接名称", max_length=100)

    # 每家服务商要填的凭据可能不同。保存服务会把整组凭据加密后写到这里，
    # 新增服务商时不用为它的凭据再加一批数据库列。
    credential_ciphertext = models.TextField("凭据密文", editable=False)
    credentials_configured_at = models.DateTimeField("凭据设置时间", editable=False)
    is_active = models.BooleanField("是否启用", default=True)
    # 默认地区和仓库只记 ERP 编码，账号新开仓也不需要先做本地绑定。
    default_site_code = models.CharField("默认地区编码", max_length=100, null=True, blank=True)
    default_warehouse_code = models.CharField("默认仓库编码", max_length=100, null=True, blank=True)
    # 用时间区分尚未同步和已同步但账号下没有仓库。
    warehouses_synced_at = models.DateTimeField("仓库最近同步时间", null=True, blank=True, editable=False)
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        db_table = "overseas_warehouse_connection"
        verbose_name = "海外仓连接"
        verbose_name_plural = verbose_name
        ordering = ["provider_code", "name", "id"]
        constraints = [
            # 同一家服务商的两条连接要能按名字区分，不同服务商可以都叫「主账号」。
            models.UniqueConstraint(
                fields=["provider_code", "name"],
                name="ow_connection_provider_name_uniq",
            ),
            # choices 用于应用层校验，这条约束也挡住绕过模型校验写入的未知编码。
            models.CheckConstraint(
                condition=models.Q(provider_code__in=["yc"]),
                name="ow_connection_provider_valid",
            ),
            models.CheckConstraint(
                condition=~models.Q(credential_ciphertext=""),
                name="ow_connection_ciphertext_present",
            ),
        ]

    def __str__(self):
        """让后台和调试输出用连接名称识别记录。"""
        return self.name
