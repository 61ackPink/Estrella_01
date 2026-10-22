"""
-*- coding: utf-8 -*-
@File  : page.py
@Author: 61ackPink
@Time : 2026/10/22 11:10
@Desc : RBAC 页面模型
"""

from django.db import models

class Page(models.Model):
    """前端目录和页面。"""

    class Type(models.TextChoices):
        DIRECTORY = "directory", "目录"
        PAGE = "page", "页面"

    name = models.CharField(
        "页面名称",
        max_length=50,
        help_text="用于菜单和页面标题展示。",
    )
    code = models.CharField(
        "页面编码",
        max_length=100,
        unique=True,
        help_text="程序使用的稳定标识，例如 system_user。",
    )
    page_type = models.CharField(
        "页面类型",
        max_length=20,
        choices=Type.choices,
        default=Type.PAGE,
    )
    parent = models.ForeignKey(
        "self",
        verbose_name="上级页面",
        on_delete=models.PROTECT,
        related_name="children",
        null=True,
        blank=True,
        help_text="顶级目录或页面不需要设置上级页面。",
    )
    route_path = models.CharField(
        "路由路径",
        max_length=255,
        blank=True,
        default="",
        help_text="前端访问路径，例如 /system/users。",
    )
    icon = models.CharField(
        "菜单图标",
        max_length=100,
        blank=True,
        default="",
    )
    sort_order = models.PositiveIntegerField(
        "排序值",
        default=0,
        help_text="数值越小，显示位置越靠前。",
    )
    is_visible = models.BooleanField(
        "菜单可见",
        default=True,
        help_text="控制是否在前端菜单中显示。",
    )
    is_active = models.BooleanField(
        "启用状态",
        default=True,
        db_index=True,
        help_text="停用后不再向角色提供该页面。",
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
        verbose_name = "页面"
        verbose_name_plural = "页面"
        ordering = ["sort_order", "id"]

    def __str__(self):
        """返回页面显示名称。"""
        return self.name

    def save(self, *args, **kwargs):
        """保存前清理页面名称、编码和路由路径。"""
        self.name = self.name.strip()
        self.code = self.code.strip().lower()
        self.route_path = self.route_path.strip()

        super().save(*args, **kwargs)

    def can_access(self):
        """判断页面当前是否允许访问。"""
        return self.is_active