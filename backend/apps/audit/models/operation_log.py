"""
-*- coding: utf-8 -*-
@File  : operation_log.py
@Author: 61ackPink
@Time  : 2026/11/11
@Desc  : 操作日志模型
"""

from django.db import models


class OperationLog(models.Model):
    """保存重要业务操作的审计记录。"""

    class Result(models.TextChoices):
        """操作结果。"""

        SUCCESS = "success", "成功"
        FAILED = "failed", "失败"

    operator = models.ForeignKey(
        "users.User",
        verbose_name="操作人",
        on_delete=models.SET_NULL,
        related_name="operation_logs",
        null=True,
        blank=True,
        help_text="用户删除后保留操作人快照。",
    )
    operator_id_snapshot = models.CharField(
        "操作人编号快照",
        max_length=100,
        blank=True,
        default="",
        db_index=True,
    )
    operator_username = models.CharField(
        "操作人用户名",
        max_length=150,
        blank=True,
        default="",
    )
    operator_nickname = models.CharField(
        "操作人昵称",
        max_length=100,
        blank=True,
        default="",
    )
    operator_role_name = models.CharField(
        "操作人角色",
        max_length=100,
        blank=True,
        default="",
    )
    module = models.CharField(
        "所属模块",
        max_length=50,
        db_index=True,
    )
    action = models.CharField(
        "动作编码",
        max_length=100,
        db_index=True,
    )
    action_name = models.CharField(
        "动作名称",
        max_length=100,
    )
    target_type = models.CharField(
        "对象类型",
        max_length=50,
        blank=True,
        default="",
    )
    target_id = models.CharField(
        "对象编号",
        max_length=100,
        blank=True,
        default="",
    )
    target_name = models.CharField(
        "对象名称",
        max_length=255,
        blank=True,
        default="",
    )
    summary = models.CharField(
        "操作摘要",
        max_length=500,
    )
    changes = models.JSONField(
        "字段变化",
        default=dict,
        blank=True,
    )
    result = models.CharField(
        "操作结果",
        max_length=20,
        choices=Result.choices,
        default=Result.SUCCESS,
        db_index=True,
    )
    failure_code = models.CharField(
        "失败编码",
        max_length=100,
        blank=True,
        default="",
    )
    failure_message = models.CharField(
        "失败原因",
        max_length=500,
        blank=True,
        default="",
    )
    ip_address = models.GenericIPAddressField(
        "IP 地址",
        null=True,
        blank=True,
    )
    request_method = models.CharField(
        "请求方法",
        max_length=10,
        blank=True,
        default="",
    )
    request_path = models.CharField(
        "请求路径",
        max_length=500,
        blank=True,
        default="",
    )
    batch_id = models.UUIDField(
        "批次编号",
        null=True,
        blank=True,
        db_index=True,
        help_text="关联同一次前端批量操作中的多条单项日志。",
    )
    request_id = models.CharField(
        "请求标识",
        max_length=100,
        blank=True,
        default="",
    )
    created_at = models.DateTimeField(
        "操作时间",
        auto_now_add=True,
        db_index=True,
    )

    class Meta:
        verbose_name = "操作日志"
        verbose_name_plural = "操作日志"
        db_table = "audit_operation_log"
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(
                fields=["operator_id_snapshot", "created_at"],
                name="audit_operator_time_idx",
            ),
            models.Index(
                fields=["target_type", "target_id", "created_at"],
                name="audit_target_time_idx",
            ),
            models.Index(
                fields=["module", "created_at"],
                name="audit_module_time_idx",
            ),
            models.Index(
                fields=["action", "created_at"],
                name="audit_action_time_idx",
            ),
            models.Index(
                fields=["result", "created_at"],
                name="audit_result_time_idx",
            ),
        ]

    def __str__(self):
        """返回便于识别的操作摘要。"""
        return self.summary
