"""
-*- coding: utf-8 -*-
@File  : accessors.py
@Author: 61ackPink
@Time  : 2026/11/17
@Desc  : 按业务用途获取文件存储
"""

from django.core.files.storage import storages


PUBLIC_MEDIA_STORAGE_ALIAS = "public_media"


def get_public_media_storage():
    """返回头像和普通商品图使用的公共图片存储。"""
    return storages[PUBLIC_MEDIA_STORAGE_ALIAS]
