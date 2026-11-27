"""
-*- coding: utf-8 -*-
@File  : models.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 待重试的文件删除记录
"""

from django.db import models


class PendingStorageDeletion(models.Model):
    """保存删除失败后仍需清理的逻辑存储对象。"""

    storage_alias = models.CharField(
        "逻辑存储名称",
        max_length=64,
        help_text="Django STORAGES 中的稳定逻辑名称，不保存访问凭据。",
    )
    object_name = models.CharField(
        "对象键",
        max_length=512,
        help_text="存储中的稳定对象键，不保存完整访问地址。",
    )
    attempt_count = models.PositiveIntegerField(
        "尝试次数",
        default=0,
    )
    last_error = models.CharField(
        "最近错误",
        max_length=255,
        blank=True,
        default="",
    )
    last_attempt_at = models.DateTimeField(
        "最近尝试时间",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(
        "创建时间",
        auto_now_add=True,
    )
    updated_at = models.DateTimeField(
        "更新时间",
        auto_now=True,
    )

    class Meta:
        db_table = "storage_pending_storage_deletion"
        verbose_name = "待清理存储对象"
        verbose_name_plural = "待清理存储对象"
        ordering = ["created_at", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["storage_alias", "object_name"],
                name="storage_pending_delete_unique",
            ),
        ]

    def __str__(self):
        """返回不含供应商凭据的对象定位信息。"""
        return f"{self.storage_alias}:{self.object_name}"
