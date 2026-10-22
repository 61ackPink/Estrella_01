"""
-*- coding: utf-8 -*-
@File  : development.py
@Author: 61ackPink
@Time  : 2026/10/21 10:51
@Desc  : Estrella 本地开发环境配置
"""

import environ
from datetime import timedelta

from .base import *  # noqa: F403

env = environ.Env()

environ.Env.read_env(BASE_DIR / ".env")  # noqa: F405

SECRET_KEY = env("DJANGO_SECRET_KEY")

DEBUG = env.bool("DJANGO_DEBUG", default=True)

ALLOWED_HOSTS = [
    "127.0.0.1",
    "localhost",
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.mysql",
        "NAME": env("DB_NAME"),
        "USER": env("DB_USER"),
        "PASSWORD": env("DB_PASSWORD"),
        "HOST": env("DB_HOST", default="localhost"),
        "PORT": env("DB_PORT", default="3306"),
        "OPTIONS": {
            "charset": "utf8mb4",
        },
        "TEST": {
            "NAME": "test_estrella",
        },
    }
}

JWT_CONFIG = {
    "SECRET_KEY": env("JWT_SECRET_KEY"),
    "ALGORITHM": env(
        "JWT_ALGORITHM",
        default="HS256",
    ),
    "ACCESS_TOKEN_LIFETIME": timedelta(
        minutes=env.int(
            "JWT_ACCESS_TOKEN_MINUTES",
            default=30,
        ),
    ),
    "REFRESH_TOKEN_LIFETIME": timedelta(
        days=env.int(
            "JWT_REFRESH_TOKEN_DAYS",
            default=7,
        ),
    ),
}
