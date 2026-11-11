"""
-*- coding: utf-8 -*-
@File  : __init__.py
@Author: 61ackPink
@Time  : 2026/11/11
@Desc  : 操作日志视图统一导出
"""

from apps.audit.api.views.operation_log import (
    OperationLogDetailView,
    OperationLogListView,
)


__all__ = [
    "OperationLogDetailView",
    "OperationLogListView",
]
