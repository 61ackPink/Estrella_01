"""
-*- coding: utf-8 -*-
@File  : __init__.py
@Author: 61ackPink
@Time  : 2026/11/17
@Desc  : 项目公共文件存储能力导出
"""

from common.storage.accessors import (
    PUBLIC_MEDIA_STORAGE_ALIAS,
    get_public_media_storage,
)
from common.storage.paths import build_uuid_storage_path
from common.storage.validators import (
    UploadedImageValidationError,
    validate_uploaded_image,
)


__all__ = [
    "UploadedImageValidationError",
    "PUBLIC_MEDIA_STORAGE_ALIAS",
    "PendingStorageDeletion",
    "build_uuid_storage_path",
    "delete_storage_object_safely",
    "get_public_media_storage",
    "register_pending_storage_deletion",
    "retry_pending_storage_deletion",
    "validate_uploaded_image",
]


def __getattr__(name):
    """Django App 加载完成后再导入模型和依赖模型的存储服务。"""
    if name == "PendingStorageDeletion":
        from common.storage.models import PendingStorageDeletion

        return PendingStorageDeletion

    service_names = {
        "delete_storage_object_safely",
        "register_pending_storage_deletion",
        "retry_pending_storage_deletion",
    }
    if name in service_names:
        from common.storage import services

        return getattr(services, name)

    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
