"""
-*- coding: utf-8 -*-
@File  : __init__.py
@Author: 61ackPink
@Time  : 2026/10/23
@Desc  : 用户认证组件统一导出
"""

from apps.users.authentication.jwt_authentication import (
    JWTAuthentication,
)

__all__ = [
    "JWTAuthentication",
]