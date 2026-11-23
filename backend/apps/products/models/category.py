"""
-*- coding: utf-8 -*-
@File  : category.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品分类模型
"""

from django.db import models
from django.db.models.functions import Lower


UNCATEGORIZED_CATEGORY_CODE = "uncategorized"


class ProductCategory(models.Model):
    """商品可以同时关联的单级分类。"""

    name = models.CharField(
        "分类名称",
        max_length=100,
    )
    # 业务分类不要求用户维护编码；系统分类使用稳定编码识别。
    code = models.CharField(
        "分类编码",
        max_length=50,
        unique=True,
        null=True,
        blank=True,
    )
    description = models.CharField(
        "分类说明",
        max_length=500,
        blank=True,
    )
    sort_order = models.PositiveIntegerField(
        "排序值",
        default=0,
    )
    is_system = models.BooleanField(
        "系统分类",
        default=False,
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
        db_table = "products_product_category"
        verbose_name = "商品分类"
        verbose_name_plural = "商品分类"
        ordering = ["sort_order", "id"]
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                name="prod_category_name_ci_uniq",
            ),
        ]
        indexes = [
            models.Index(
                fields=["is_active", "sort_order", "id"],
                name="prod_category_state_idx",
            ),
        ]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        """保存前清理用户输入，空编码统一保存为 NULL。"""
        self.name = self.name.strip()
        self.code = (self.code or "").strip().lower() or None
        self.description = self.description.strip()
        super().save(*args, **kwargs)
