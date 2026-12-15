"""
-*- coding: utf-8 -*-
@File  : test.py
@Author: 61ackPink
@Time  : 2026/11/17
@Desc  : Estrella 自动测试配置
"""

from .development import *  # noqa: F403
from .storage import build_memory_storages


# 自动测试不得读写本地正式媒体目录或真实对象存储。
STORAGE_PROVIDER = "memory"
STORAGES = build_memory_storages()

# 自动化测试时关闭 SQL 性能监控。
MIDDLEWARE = [
    middleware for middleware in MIDDLEWARE
    if middleware != "common.database.middleware.SQLMonitorMiddleware"
]