"""
-*- coding: utf-8 -*-
@File  : __init__.py
@Author: 61ackPink
@Time  : 2026/10/22
@Desc  : 用户模块 API 视图统一导出
"""

from apps.users.api.views.register import UserRegisterView

__all__ = [
    "UserRegisterView",
]