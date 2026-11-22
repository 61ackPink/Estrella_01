"""
-*- coding: utf-8 -*-
@File  : private_access.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 私有文件短期签名访问服务
"""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import PurePosixPath

from django.conf import settings
from django.utils import timezone
from django.utils.http import content_disposition_header

from common.storage.accessors import get_private_media_storage


logger = logging.getLogger(__name__)

DEFAULT_PRIVATE_ACCESS_EXPIRES_SECONDS = 300
MIN_PRIVATE_ACCESS_EXPIRES_SECONDS = 60
MAX_PRIVATE_ACCESS_EXPIRES_SECONDS = 3600


class PrivateStorageAccessError(ValueError):
    """私有文件访问参数或签名地址生成失败。"""

    def __init__(self, message, *, code):
        self.message = message
        self.code = code
        super().__init__(message)


@dataclass(frozen=True)
class PrivateStorageAccess:
    """保存不会持久化的短期私有文件访问结果。"""

    url: str
    expires_at: datetime


def create_private_storage_access(
    object_name,
    *,
    download_name=None,
    expires_in=None,
):
    """为支持签名地址的私有对象存储生成短期 GET 地址。"""
    normalized_name = _normalize_private_object_name(object_name)
    resolved_expires = _resolve_private_access_expires(expires_in)
    parameters = _build_response_parameters(download_name)
    storage = get_private_media_storage()

    try:
        url = storage.url(
            normalized_name,
            parameters=parameters or None,
            expire=resolved_expires,
            http_method="GET",
        )
    except (TypeError, NotImplementedError) as exc:
        raise PrivateStorageAccessError(
            "当前私有存储后端不支持短期签名地址。",
            code="private_storage_signed_url_unsupported",
        ) from exc
    except Exception as exc:
        logger.exception(
            "私有文件签名地址生成失败，object_name=%s",
            normalized_name,
        )
        raise PrivateStorageAccessError(
            "私有文件访问地址生成失败。",
            code="private_storage_access_failed",
        ) from exc

    if not str(url).strip():
        raise PrivateStorageAccessError(
            "私有文件访问地址生成失败。",
            code="private_storage_access_failed",
        )

    return PrivateStorageAccess(
        url=url,
        expires_at=(
            timezone.now() + timedelta(seconds=resolved_expires)
        ),
    )


def _normalize_private_object_name(object_name):
    """拒绝空值、绝对路径和目录穿越对象键。"""
    value = str(object_name or "").strip().replace("\\", "/")
    path = PurePosixPath(value)
    if (
        not value
        or value.endswith("/")
        or path.is_absolute()
        or ".." in path.parts
        or str(path) in {"", "."}
    ):
        raise PrivateStorageAccessError(
            "私有文件对象键不合法。",
            code="private_storage_object_name_invalid",
        )
    return str(path)


def _resolve_private_access_expires(expires_in):
    """使用配置默认值并限制签名地址有效期。"""
    value = (
        getattr(
            settings,
            "PRIVATE_STORAGE_URL_EXPIRE_SECONDS",
            DEFAULT_PRIVATE_ACCESS_EXPIRES_SECONDS,
        )
        if expires_in is None
        else expires_in
    )
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or not MIN_PRIVATE_ACCESS_EXPIRES_SECONDS
        <= value
        <= MAX_PRIVATE_ACCESS_EXPIRES_SECONDS
    ):
        raise PrivateStorageAccessError(
            "私有文件访问地址有效期必须在 60 到 3600 秒之间。",
            code="private_storage_expiry_invalid",
        )
    return value


def _build_response_parameters(download_name):
    """安全生成对象存储下载响应头参数。"""
    if download_name is None:
        return {}

    value = str(download_name).replace("\\", "/")
    filename = PurePosixPath(value).name.strip()
    if (
        not filename
        or "\r" in filename
        or "\n" in filename
    ):
        raise PrivateStorageAccessError(
            "私有文件下载名称不合法。",
            code="private_storage_download_name_invalid",
        )

    return {
        "ResponseContentDisposition": content_disposition_header(
            True,
            filename[:255],
        ),
    }
