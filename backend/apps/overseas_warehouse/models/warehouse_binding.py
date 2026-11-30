"""
-*- coding: utf-8 -*-
@File  : warehouse_binding.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 保存仓库与实际 ERP 账号的绑定
"""

from django.db import models

from apps.overseas_warehouse.models.connection import OverseasWarehouseConnection


class OverseasWarehouseBinding(models.Model):
    """记录这个 ERP 仓库以后要用哪条连接查询。"""

    # 仓库还在用这条连接时，管理员要先处理绑定，不能删掉连接留下断开的仓库。
    connection = models.ForeignKey(
        OverseasWarehouseConnection,
        on_delete=models.PROTECT,
        related_name="warehouse_bindings",
        verbose_name="海外仓连接",
    )
    warehouse_code = models.CharField("ERP 仓库编码", max_length=100)
    warehouse_name = models.CharField("ERP 仓库名称", max_length=200, null=True, blank=True)
    site_code = models.CharField("ERP 站点编码", max_length=100, null=True, blank=True)
    created_at = models.DateTimeField("创建时间", auto_now_add=True)

    class Meta:
        db_table = "overseas_warehouse_binding"
        verbose_name = "海外仓仓库绑定"
        verbose_name_plural = verbose_name
        ordering = ["warehouse_code", "id"]
        constraints = [
            # 两个账号可能都返回 055，只有同一账号的同一个仓不能绑定两次。
            models.UniqueConstraint(
                fields=["connection", "warehouse_code"],
                name="ow_binding_connection_warehouse_uniq",
            ),
        ]

    def __str__(self):
        """在调试时用连接编号和仓库编码共同标识绑定。"""
        return f"{self.connection_id}/{self.warehouse_code}"
