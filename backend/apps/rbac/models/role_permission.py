"""
-*- coding: utf-8 -*-
@File  : role_permission.py
@Author: 61ackPink
@Time  : 2026/10/22
@Desc  : RBAC 角色与操作权限关联模型
"""

from django.db import models


class RolePermission(models.Model):
    """角色与操作权限的关联关系。"""

    role = models.ForeignKey(
        "Role",
        verbose_name="角色",
        on_delete=models.CASCADE,
        related_name="permission_relations",
    )
    permission = models.ForeignKey(
        "Permission",
        verbose_name="操作权限",
        on_delete=models.CASCADE,
        related_name="role_relations",
    )
    created_at = models.DateTimeField(
        "授权时间",
        auto_now_add=True,
    )

    class Meta:
        db_table = "rbac_role_permission"
        verbose_name = "角色权限关联"
        verbose_name_plural = "角色权限关联"
        ordering = ["role_id", "permission_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["role", "permission"],
                name="rbac_unique_role_permission",
            ),
        ]

    def __str__(self):
        """返回角色与权限的关联说明。"""
        return f"{self.role} - {self.permission}"