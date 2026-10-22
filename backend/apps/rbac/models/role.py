"""
-*- coding: utf-8 -*-
@File  : role.py
@Author: 61ackPink
@Time  : 2026/10/22
@Desc  : RBAC 角色模型
"""

from django.core.validators import RegexValidator
from django.db import models

class Role(models.Model):
    """用户主要角色。"""

    code_validator = RegexValidator(
        regex=r"^[a-z][a-z0-9_]{1,49}$",
        message=(
            "角色编码长度必须为 2～50 个字符，"
            "只能包含小写字母、数字和下划线，"
            "并且必须以小写字母开头。"
        ),
    )

    name = models.CharField(
        "角色名称",
        max_length=50,
        unique=True,
        help_text="用于页面展示的角色名称。",
    )
    code = models.CharField(
        "角色编码",
        max_length=50,
        unique=True,
        validators=[code_validator],
        help_text="程序使用的稳定标识，例如 admin、employee。",
    )
    description = models.TextField(
        "角色说明",
        blank=True,
        default="",
    )
    pages = models.ManyToManyField(
        "Page",
        verbose_name="可访问页面",
        through="RolePage",
        related_name="roles",
        blank=True,
        help_text="该角色可以查看和访问的页面。",
    )
    permissions = models.ManyToManyField(
        "Permission",
        verbose_name="操作权限",
        through="RolePermission",
        related_name="roles",
        blank=True,
        help_text="该角色可以执行的接口操作。",
    )
    is_system = models.BooleanField(
        "系统角色",
        default=False,
        help_text="系统角色由程序初始化，不能随意删除或修改编码。",
    )
    is_active = models.BooleanField(
        "启用状态",
        default=True,
        db_index=True,
        help_text="停用后不能再分配给用户，也不能继续提供权限。",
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
        verbose_name = "角色"
        verbose_name_plural = "角色"
        ordering = ["name"]

    def __str__(self):
        """返回角色显示名称。"""
        return self.name

    def save(self, *args, **kwargs):
        """保存前清理角色名称并统一角色编码格式。"""
        self.name = self.name.strip()
        self.code = self.code.strip().lower()

        super().save(*args, **kwargs)

    def can_assign(self):
        """判断该角色当前是否允许分配给用户。"""
        return self.is_active