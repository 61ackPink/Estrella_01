"""
-*- coding: utf-8 -*-
@File  : backends.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 私有文件本地与自动测试存储后端
"""

from django.core.files.storage import (
    FileSystemStorage,
    InMemoryStorage,
)


class PrivateStorageURLMixin:
    """禁止非对象存储后端生成未经授权的公开文件地址。"""

    def url(self, name):
        """私有文件必须经业务授权接口读取。"""
        raise NotImplementedError(
            "当前私有存储后端不支持签名地址。"
        )


class PrivateFileSystemStorage(
    PrivateStorageURLMixin,
    FileSystemStorage,
):
    """本地私有文件存储，不暴露 MEDIA_URL。"""


class PrivateInMemoryStorage(
    PrivateStorageURLMixin,
    InMemoryStorage,
):
    """自动测试私有文件存储，不生成公开地址。"""
