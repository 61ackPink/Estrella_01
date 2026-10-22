"""
-*- coding: utf-8 -*-
@File  : permission.py
@Author: 61ackPink
@Time  : 2026/10/22
@Desc  : RBAC 操作权限模型
"""

from django.core.validators import RegexValidator
from django.db import models


class Permission(models.Model):
    """接口操作权限。"""

    code_validator = RegexValidator(
        regex=r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$",
        message=(
            "权限编码应使用小写字母、数字和下划线，"
            "并采用“模块.操作”格式，例如 users.create。"
        ),
    )

    name = models.CharField(
        "权限名称",
        max_length=50,
        help_text="用于页面展示，例如新增用户。",
    )
    code = models.CharField(
        "权限编码",
        max_length=100,
        unique=True,
        validators=[code_validator],
        help_text="接口鉴权使用的稳定标识，例如 users.create。",
    )
    page = models.ForeignKey(
        "Page",
        verbose_name="所属页面",
        on_delete=models.PROTECT,
        related_name="permissions",
        null=True,
        blank=True,
        help_text="纯后端权限可以不关联页面。",
    )
    description = models.TextField(
        "权限说明",
        blank=True,
        default="",
    )
    is_system = models.BooleanField(
        "系统权限",
        default=False,
        help_text="系统权限由程序初始化，不能随意删除或修改编码。",
    )
    is_active = models.BooleanField(
        "启用状态",
        default=True,
        db_index=True,
        help_text="停用后该权限不再生效。",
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
        verbose_name = "操作权限"
        verbose_name_plural = "操作权限"
        ordering = ["code"]

    def __str__(self):
        """返回权限显示名称。"""
        return self.name

    def save(self, *args, **kwargs):
        """保存前清理权限名称并统一权限编码格式。"""
        self.name = self.name.strip()
        self.code = self.code.strip().lower()

        super().save(*args, **kwargs)

    def can_use(self):
        """判断权限当前是否有效。"""
        return self.is_active