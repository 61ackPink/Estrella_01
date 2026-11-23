"""
-*- coding: utf-8 -*-
@File  : tag.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品标签模型
"""

from django.db import models
from django.db.models.functions import Lower


class ProductTag(models.Model):
    """用于辅助筛选商品特征或用途的标签。"""

    name = models.CharField(
        "标签名称",
        max_length=50,
    )
    description = models.CharField(
        "标签说明",
        max_length=500,
        blank=True,
    )
    is_active = models.BooleanField(
        "是否启用",
        default=True,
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
        db_table = "products_product_tag"
        verbose_name = "商品标签"
        verbose_name_plural = "商品标签"
        ordering = ["name", "id"]
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                name="prod_tag_name_ci_uniq",
            ),
        ]
        indexes = [
            models.Index(
                fields=["is_active", "name", "id"],
                name="prod_tag_state_idx",
            ),
        ]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        """保存前清理名称和说明两侧空白。"""
        self.name = self.name.strip()
        self.description = self.description.strip()
        super().save(*args, **kwargs)
