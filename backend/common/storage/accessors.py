"""
-*- coding: utf-8 -*-
@File  : accessors.py
@Author: 61ackPink
@Time  : 2026/11/17
@Desc  : 按业务用途获取文件存储
"""

from django.core.files.storage import storages
from django.core.files.storage.handler import InvalidStorageError
from django.core.exceptions import ImproperlyConfigured


PUBLIC_MEDIA_STORAGE_ALIAS = "public_media"
PRIVATE_MEDIA_STORAGE_ALIAS = "private_media"


def get_public_media_storage():
    """返回头像和普通商品图使用的公共图片存储。"""
    return storages[PUBLIC_MEDIA_STORAGE_ALIAS]


def get_private_media_storage():
    """返回附件使用的私有存储，禁止静默回退到公共桶。"""
    try:
        return storages[PRIVATE_MEDIA_STORAGE_ALIAS]
    except InvalidStorageError as exc:
        raise ImproperlyConfigured(
            "私有文件存储尚未配置；R2 环境需要设置 "
            "PRIVATE_STORAGE_BUCKET。"
        ) from exc
