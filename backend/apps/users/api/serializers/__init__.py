"""
-*- coding: utf-8 -*-
@File  : __init__.py
@Author: 61ackPink
@Time  : 2026/10/22
@Desc  : 用户模块序列化器统一导出
"""

from apps.users.api.serializers.register import UserRegisterSerializer

__all__ = [
    "UserRegisterSerializer",
]