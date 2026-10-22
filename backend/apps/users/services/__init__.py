"""
-*- coding: utf-8 -*-
@File  : __init__.py
@Author: 61ackPink
@Time  : 2026/10/22
@Desc  : 用户业务服务统一导出
"""

from .user_service import create_user

__all__ = [
    "create_user",
]