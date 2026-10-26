"""
-*- coding: utf-8 -*-
@File  : registration_attempt.py
@Author: 61ackPink
@Time  : 2026/10/26
@Desc  : 用户注册记录
"""

from django.db import models


class RegistrationAttempt(models.Model):
    """记录成功提交的注册申请。"""

    user = models.OneToOneField(
        "users.User",
        verbose_name="注册用户",
        on_delete=models.SET_NULL,
        related_name="registration_attempt",
        null=True,
        blank=True,
    )
    ip_address = models.GenericIPAddressField(
        "IP地址",
        db_index=True,
    )
    device_id = models.CharField(
        "设备编号",
        max_length=64,
        db_index=True,
    )
    created_at = models.DateTimeField(
        "注册时间",
        auto_now_add=True,
        db_index=True,
    )

    class Meta:
        verbose_name = "用户注册记录"
        verbose_name_plural = "用户注册记录"
        ordering = [
            "-created_at",
        ]
        db_table = "users_registration_attempt"
        indexes = [
            models.Index(
                fields=[
                    "ip_address",
                    "created_at",
                ],
                name="users_reg_ip_time_idx",
            ),
            models.Index(
                fields=[
                    "device_id",
                    "created_at",
                ],
                name="users_reg_device_time_idx",
            ),
        ]

    def __str__(self):
        """显示注册用户和IP地址。"""
        username = (
            self.user.username
            if self.user
            else "用户已删除"
        )

        return f"{username} - {self.ip_address}"