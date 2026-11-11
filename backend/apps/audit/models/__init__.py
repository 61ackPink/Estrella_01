"""
-*- coding: utf-8 -*-
@File  : __init__.py
@Author: 61ackPink
@Time  : 2026/11/11
@Desc  : 操作日志模型统一导出
"""

from apps.audit.models.operation_log import OperationLog


__all__ = [
    "OperationLog",
]
