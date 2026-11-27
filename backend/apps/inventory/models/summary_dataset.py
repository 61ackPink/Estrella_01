"""
-*- coding: utf-8 -*-
@File  : summary_dataset.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 保存一次跨仓汇总，供翻页和导出使用
"""

from uuid import uuid4

from django.conf import settings
from django.db import models


class InventorySummaryDataset(models.Model):
    """短期保存已经算好的汇总和它使用的数据来源。"""

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="创建者", on_delete=models.CASCADE,
        related_name="inventory_summary_datasets",
    )
    filters = models.JSONField("查询条件", default=dict)
    rows = models.JSONField("固定汇总结果", default=list)
    source_versions = models.JSONField("仓库快照记录", default=list)
    mapping_versions = models.JSONField("商品映射记录", default=list)
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    expires_at = models.DateTimeField("失效时间", db_index=True)

    class Meta:
        db_table = "inventory_summary_dataset"
        verbose_name = "跨仓库存数据集"
        verbose_name_plural = verbose_name
        indexes = [
            models.Index(fields=["owner", "expires_at"], name="inv_dataset_owner_expiry_idx"),
        ]
