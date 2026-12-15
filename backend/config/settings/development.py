"""
-*- coding: utf-8 -*-
@File  : development.py
@Author: 61ackPink
@Time  : 2026/10/21 10:51
@Desc  : Estrella 本地开发环境配置
"""

import environ
from datetime import timedelta

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403
from .storage import build_local_storages, build_r2_storages

from corsheaders.defaults import default_headers

env = environ.Env()

environ.Env.read_env(BASE_DIR / ".env")  # noqa: F405

SECRET_KEY = env("DJANGO_SECRET_KEY")

DEBUG = env.bool("DJANGO_DEBUG", default=True)

# SQL 性能监控，仅在开发调试模式下启用。
if DEBUG:
    MIDDLEWARE = [
        "common.database.middleware.SQLMonitorMiddleware",
        *MIDDLEWARE,
    ]

ALLOWED_HOSTS = [
    "127.0.0.1",
    "localhost",
]

# 本地前端地址
CORS_ALLOWED_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

# 允许前端发送项目自定义请求头
CORS_ALLOW_HEADERS = (
    *default_headers,
    "x-device-id",
    # 每个请求使用独立 request_id；同一次批量操作额外共享 batch_id。
    "x-request-id",
    "x-batch-id",
)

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

# 文件存储。
STORAGE_PROVIDER = env(
    "STORAGE_PROVIDER",
    default="local",
).strip().lower()

if STORAGE_PROVIDER == "local":
    STORAGES = build_local_storages(
        private_root=PRIVATE_MEDIA_ROOT,  # noqa: F405
    )
elif STORAGE_PROVIDER == "r2":
    PRIVATE_STORAGE_URL_EXPIRE_SECONDS = env.int(
        "PRIVATE_STORAGE_URL_EXPIRE_SECONDS",
        default=300,
    )
    STORAGES = build_r2_storages(
        access_key=env(
            "R2_ACCESS_KEY_ID",
            default="",
        ),
        secret_key=env(
            "R2_SECRET_ACCESS_KEY",
            default="",
        ),
        endpoint_url=env(
            "R2_ENDPOINT_URL",
            default="",
        ),
        bucket_name=env(
            "PUBLIC_STORAGE_BUCKET",
            default="",
        ),
        public_base_url=env(
            "PUBLIC_STORAGE_BASE_URL",
            default="",
        ),
        private_bucket_name=env(
            "PRIVATE_STORAGE_BUCKET",
            default="",
        ),
        private_url_expire=(
            PRIVATE_STORAGE_URL_EXPIRE_SECONDS
        ),
    )
else:
    raise ImproperlyConfigured(
        "STORAGE_PROVIDER 只支持 local 或 r2。"
    )
