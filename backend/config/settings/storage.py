"""
-*- coding: utf-8 -*-
@File  : storage.py
@Author: 61ackPink
@Time  : 2026/11/17
@Desc  : Estrella 文件存储配置构建函数
"""

from copy import deepcopy
from urllib.parse import urlparse

from django.core.exceptions import ImproperlyConfigured


def build_local_storages():
    """返回本地文件系统存储配置。"""
    storage = {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    }

    return {
        "default": deepcopy(storage),
        "public_media": deepcopy(storage),
    }


def build_memory_storages():
    """返回仅供自动测试使用的内存存储配置。"""
    storage = {
        "BACKEND": "django.core.files.storage.InMemoryStorage",
    }

    return {
        "default": deepcopy(storage),
        "public_media": deepcopy(storage),
    }


def build_r2_storages(
    *,
    access_key,
    secret_key,
    endpoint_url,
    bucket_name,
    public_base_url,
):
    """返回通过 S3 兼容接口连接 Cloudflare R2 的配置。"""
    values = {
        "R2_ACCESS_KEY_ID": access_key,
        "R2_SECRET_ACCESS_KEY": secret_key,
        "R2_ENDPOINT_URL": endpoint_url,
        "PUBLIC_STORAGE_BUCKET": bucket_name,
        "PUBLIC_STORAGE_BASE_URL": public_base_url,
    }
    missing_names = [
        name
        for name, value in values.items()
        if not str(value).strip()
    ]

    if missing_names:
        raise ImproperlyConfigured(
            "R2 文件存储缺少环境变量："
            f"{', '.join(missing_names)}。"
        )

    parsed_public_url = urlparse(public_base_url.strip())

    if (
        parsed_public_url.scheme not in {"http", "https"}
        or not parsed_public_url.netloc
        or parsed_public_url.path not in {"", "/"}
        or parsed_public_url.params
        or parsed_public_url.query
        or parsed_public_url.fragment
    ):
        raise ImproperlyConfigured(
            "PUBLIC_STORAGE_BASE_URL 必须是只包含协议和域名的地址。"
        )

    options = {
        "access_key": access_key.strip(),
        "secret_key": secret_key.strip(),
        "bucket_name": bucket_name.strip(),
        "endpoint_url": endpoint_url.strip().rstrip("/"),
        "region_name": "auto",
        "signature_version": "s3v4",
        "custom_domain": parsed_public_url.netloc,
        "url_protocol": f"{parsed_public_url.scheme}:",
        "querystring_auth": False,
        "file_overwrite": False,
        "default_acl": None,
    }
    storage = {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": options,
    }

    return {
        "default": deepcopy(storage),
        "public_media": deepcopy(storage),
    }
