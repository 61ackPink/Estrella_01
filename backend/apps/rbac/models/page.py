"""
-*- coding: utf-8 -*-
@File  : page.py
@Author: 61ackPink
@Time : 2026/10/22 11:10
@Desc : RBAC 页面模型
"""

import re

from django.core.exceptions import ValidationError
from django.db import models


COMPONENT_KEY_PATTERN = re.compile(r"^[a-z][a-z0-9-]*$")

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
    component_key = models.CharField(
        "前端组件标识",
        max_length=100,
        null=True,
        blank=True,
        help_text="前端组件注册表使用的标识，不保存Vue文件路径。",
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

        if self.component_key:
            self.component_key = self.component_key.strip()

        if self.page_type == self.Type.DIRECTORY:
            self.component_key = None

        super().save(*args, **kwargs)

    def clean(self):
        """检查页面类型与前端组件标识是否匹配。"""
        super().clean()

        component_key = (
            self.component_key.strip()
            if self.component_key
            else None
        )

        if self.page_type == self.Type.DIRECTORY:
            if component_key:
                raise ValidationError({
                    "component_key": "目录不能设置前端组件。",
                })

            self.component_key = None
            return

        if not component_key:
            raise ValidationError({
                "component_key": "普通页面必须选择前端组件。",
            })

        if not COMPONENT_KEY_PATTERN.fullmatch(component_key):
            raise ValidationError({
                "component_key": (
                    "组件标识只能包含小写字母、数字和短横线。"
                ),
            })

        self.component_key = component_key

    def can_access(self):
        """判断页面当前是否允许访问。"""
        return self.is_active
