"""
-*- coding: utf-8 -*-
@File  : base.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : Estrella 后端公共配置
"""

from pathlib import Path

from config.settings.storage import build_local_storages

# base.py 位于 backend/config/settings/，因此需要向上三级找到 backend/。
BASE_DIR = Path(__file__).resolve().parent.parent.parent

# Django 内置应用。
# 后续新增APP后，逐步增加到列表中
INSTALLED_APPS = [
    "corsheaders",
    "rest_framework",

    "common.storage.apps.StorageConfig",
    "apps.users",
    "apps.rbac",
    "apps.dashboard",
    "apps.audit",
    "apps.assets",
    "apps.products",
    "apps.overseas_warehouse",
    "apps.inventory",
    "apps.inventory_old",
    "apps.data_collectors",
    "apps.integrations",    # 第三方数据集成
    "apps.warehouse",
]

AUTH_USER_MODEL = "users.User"

# 配置密码规则
AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": (
            "django.contrib.auth.password_validation."
            "UserAttributeSimilarityValidator"
        ),
    },
    {
        "NAME": (
            "django.contrib.auth.password_validation."
            "MinimumLengthValidator"
        ),
        "OPTIONS": {
            "min_length": 8,
        },
    },
    {
        "NAME": (
            "django.contrib.auth.password_validation."
            "CommonPasswordValidator"
        ),
    },
    {
        "NAME": (
            "django.contrib.auth.password_validation."
            "NumericPasswordValidator"
        ),
    },
]

# 中间件
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    # "django.contrib.sessions.middleware.SessionMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    # "django.contrib.auth.middleware.AuthenticationMiddleware",
    # "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

# 当前项目是前后端分离的 API 服务，暂不使用 Django 模板。
TEMPLATES = []

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# 后台界面和 Django 内置提示优先使用简体中文。
LANGUAGE_CODE = "zh-hans"

# 项目当前的业务时区。
TIME_ZONE = "Asia/Shanghai"

USE_I18N = True
USE_TZ = True

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    # 自定义JSON响应格式
    "DEFAULT_RENDERER_CLASSES": [
        "common.api.renderers.CustomJSONRenderer",
    ],
    # 统一异常总体提示，并保留 DRF 的字段错误结构。
    "EXCEPTION_HANDLER": "common.api.exceptions.custom_exception_handler",
    # 使用项目自定义JWT认证。
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "apps.users.authentication.JWTAuthentication",
    ],

    # 权限由具体接口显式声明。
    "DEFAULT_PERMISSION_CLASSES": [],

    # 不加载Django默认的AnonymousUser。
    "UNAUTHENTICATED_USER": None,
}

# ================== 公共缓存配置 ==================

CACHES = {
    "default": {
        # 使用 Django 本地内存缓存。
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",

        # 缓存实例名称。
        "LOCATION": "estrella-default",

        # 默认缓存时间，单位为秒，默认 5 分钟。
        # 各业务模块可以单独指定缓存时间。
        "TIMEOUT": 5 * 60,

        # 缓存键统一前缀。
        "KEY_PREFIX": "estrella",

        "OPTIONS": {
            # 最大缓存条目数。
            "MAX_ENTRIES": 1000,

            # 达到容量上限时，清理约三分之一的缓存条目。
            "CULL_FREQUENCY": 3,
        },
    },
}

# ================== 日志配置 ==================
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "sensitive_data": {
            "()": "common.logging.filters.SensitiveDataFilter",
        },
    },
    "formatters": {
        "color_console": {
            "()": "common.logging.formatters.ColorConsoleFormatter",
            "format": (
                "%(icon)s %(levelname)-18s | "
                "%(asctime)s | "
                "%(name)s:%(lineno)d | "
                "%(message)s"
            ),
            "datefmt": "%H:%M:%S",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "level": "DEBUG",
            "formatter": "color_console",
            "filters": [
                "sensitive_data",
            ],
            "stream": "ext://sys.stdout",
        },
    },
    "loggers": {
        "django": {
            "handlers": [
                "console",
            ],
            "level": "INFO",
            "propagate": False,
        },
        "django.db.backends": {
            "handlers": [
                "console",
            ],
            "level": "WARNING",
            "propagate": False,
        },
        "apps": {
            "handlers": [
                "console",
            ],
            "level": "DEBUG",
            "propagate": False,
        },
        "common": {
            "handlers": [
                "console",
            ],
            "level": "DEBUG",
            "propagate": False,
        },
    },
    "root": {
        "handlers": [
            "console",
        ],
        "level": "INFO",
    },
}

# 用户上传的文件
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"
PRIVATE_MEDIA_ROOT = BASE_DIR / "private_media"
PRIVATE_STORAGE_URL_EXPIRE_SECONDS = 300

# 业务代码通过逻辑存储名称访问文件，不直接依赖具体供应商。
STORAGE_PROVIDER = "local"
STORAGES = build_local_storages(
    private_root=PRIVATE_MEDIA_ROOT,
)

# 用户注册次数限制
REGISTRATION_LIMIT = {
    # 同一个IP每天最多提交的注册申请数量
    "IP_DAILY": 20,

    # 同一个浏览器每天最多提交的注册申请数量
    "DEVICE_DAILY": 3,
}
