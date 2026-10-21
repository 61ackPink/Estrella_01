"""
-*- coding: utf-8 -*-
@File  : development.py
@Author: 61ackPink
@Time  : 2026/10/21 10:51
@Desc  : Estrella 本地开发环境配置
"""

from .base import *  # noqa: F403


# 该密钥仅用于本地开发，不能用于生产环境。
SECRET_KEY = "django-insecure-estrella-local-development-only"

DEBUG = True

ALLOWED_HOSTS = [
    "127.0.0.1",
    "localhost",
]


# 暂时保留 SQLite，只用于项目配置检查。
# 第一次迁移前必须替换为 MySQL 8。
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",  # noqa: F405
    }
}