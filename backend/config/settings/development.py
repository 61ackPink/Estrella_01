"""
-*- coding: utf-8 -*-
@File  : development.py.py
@Author: 61ackPink
@Time : 2026/10/21 10:51
@Desc : 
"""
"""
Estrella 本地开发环境配置。

该配置仅供本机开发使用，不能直接用于生产环境。
"""

from .base import *  # noqa: F403


# 当前密钥只用于本地开发。
# 后续引入环境变量配置后，再从本机 .env 文件读取。
SECRET_KEY = "django-insecure-estrella-local-development-only"

DEBUG = True

ALLOWED_HOSTS = [
    "127.0.0.1",
    "localhost",
]


# 当前暂时保留 Django 默认的 SQLite 配置，只用于项目配置检查。
# 在第一次执行数据库迁移之前，会替换为 MySQL 8 配置。
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",  # noqa: F405
    }
}