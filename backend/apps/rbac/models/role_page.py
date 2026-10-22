"""
-*- coding: utf-8 -*-
@File  : role_page.py
@Author: 61ackPink
@Time  : 2026/10/22
@Desc  : RBAC 角色与页面关联模型
"""

from django.db import models


class RolePage(models.Model):
    """角色与可访问页面的关联关系。"""

    role = models.ForeignKey(
        "Role",
        verbose_name="角色",
        on_delete=models.CASCADE,
        related_name="page_relations",
    )
    page = models.ForeignKey(
        "Page",
        verbose_name="页面",
        on_delete=models.CASCADE,
        related_name="role_relations",
    )
    created_at = models.DateTimeField(
        "授权时间",
        auto_now_add=True,
    )

    class Meta:
        db_table = "rbac_role_page"
        verbose_name = "角色页面关联"
        verbose_name_plural = "角色页面关联"
        ordering = ["role_id", "page_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["role", "page"],
                name="rbac_unique_role_page",
            ),
        ]

    def __str__(self):
        """返回角色与页面的关联说明。"""
        return f"{self.role} - {self.page}"