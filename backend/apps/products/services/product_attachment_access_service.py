"""
-*- coding: utf-8 -*-
@File  : product_attachment_access_service.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品附件签名地址、本地文件流和外部链接访问解析服务
"""

import logging
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from pathlib import PurePosixPath

from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.core.files.base import File
from django.core.validators import URLValidator

from apps.products.exceptions import ProductAttachmentAccessError
from apps.products.models import ProductAttachment
from common.storage import (
    PrivateStorageAccessError,
    create_private_storage_access,
    get_private_media_storage,
)


logger = logging.getLogger(__name__)
_HTTP_URL_VALIDATOR = URLValidator(schemes=["http", "https"])


class ProductAttachmentAccessType(str, Enum):
    """附件授权后的三种访问交付方式。"""

    SIGNED_URL = "signed_url"
    LOCAL_FILE = "local_file"
    EXTERNAL_URL = "external_url"


@dataclass(frozen=True)
class ProductAttachmentAccessResult:
    """不暴露私有对象键的商品附件访问结果。"""

    attachment_id: int
    product_id: int
    source_type: str
    attachment_type: str
    attachment_name: str
    access_type: ProductAttachmentAccessType
    url: str = ""
    expires_at: datetime | None = None
    file: File | None = None
    download_name: str = ""
    mime_type: str = ""
    file_size: int | None = None


def resolve_product_attachment_access(*, product_id, attachment_id):
    """按商品归属解析外链、签名地址或受保护的本地文件流。"""
    try:
        attachment = ProductAttachment.objects.get(
            pk=attachment_id,
            product_id=product_id,
        )
    except ProductAttachment.DoesNotExist as exc:
        raise ProductAttachmentAccessError(
            "商品附件不存在。",
            code="product_attachment_not_found",
        ) from exc

    if (
        attachment.source_type
        == ProductAttachment.SourceType.EXTERNAL_URL
    ):
        external_url = _validate_external_access_url(
            attachment.external_url,
        )
        return ProductAttachmentAccessResult(
            attachment_id=attachment.pk,
            product_id=attachment.product_id,
            source_type=attachment.source_type,
            attachment_type=attachment.attachment_type,
            attachment_name=attachment.name,
            access_type=ProductAttachmentAccessType.EXTERNAL_URL,
            url=external_url,
        )

    if attachment.source_type != ProductAttachment.SourceType.FILE:
        raise ProductAttachmentAccessError(
            "商品附件来源无效。",
            code="product_attachment_source_invalid",
        )

    object_name = _normalize_attachment_object_name(
        attachment.object_name,
    )
    storage = _get_available_private_storage(attachment.pk)
    _ensure_private_object_exists(
        storage=storage,
        attachment=attachment,
        object_name=object_name,
    )

    try:
        signed_access = create_private_storage_access(
            object_name,
            download_name=attachment.original_filename,
        )
    except PrivateStorageAccessError as exc:
        if exc.code != "private_storage_signed_url_unsupported":
            raise ProductAttachmentAccessError(
                "商品附件暂时无法访问。",
                code="product_attachment_access_unavailable",
            ) from exc
        return _open_protected_local_file(
            storage=storage,
            attachment=attachment,
            object_name=object_name,
        )
    except ImproperlyConfigured as exc:
        raise ProductAttachmentAccessError(
            "商品附件暂时无法访问。",
            code="product_attachment_access_unavailable",
        ) from exc

    return ProductAttachmentAccessResult(
        attachment_id=attachment.pk,
        product_id=attachment.product_id,
        source_type=attachment.source_type,
        attachment_type=attachment.attachment_type,
        attachment_name=attachment.name,
        access_type=ProductAttachmentAccessType.SIGNED_URL,
        url=signed_access.url,
        expires_at=signed_access.expires_at,
        download_name=attachment.original_filename,
        mime_type=attachment.mime_type,
        file_size=attachment.file_size,
    )


def _get_available_private_storage(attachment_id):
    """取得私有存储并隐藏配置异常详情。"""
    try:
        return get_private_media_storage()
    except ImproperlyConfigured as exc:
        logger.exception(
            "商品附件私有存储未配置，attachment_id=%s",
            attachment_id,
        )
        raise ProductAttachmentAccessError(
            "商品附件暂时无法访问。",
            code="product_attachment_access_unavailable",
        ) from exc


def _validate_external_access_url(external_url):
    """拒绝异常历史数据中的非 HTTP/HTTPS 外部链接。"""
    normalized_url = str(external_url or "").strip()
    try:
        _HTTP_URL_VALIDATOR(normalized_url)
    except ValidationError as exc:
        raise ProductAttachmentAccessError(
            "商品附件外部链接无效。",
            code="product_attachment_external_url_invalid",
        ) from exc
    return normalized_url


def _normalize_attachment_object_name(object_name):
    """在访问存储前重新约束商品附件对象键命名空间。"""
    value = str(object_name or "").strip().replace("\\", "/")
    path = PurePosixPath(value)
    if (
        not value
        or value.endswith("/")
        or path.is_absolute()
        or ".." in path.parts
        or not value.startswith("products/attachments/")
    ):
        raise ProductAttachmentAccessError(
            "商品附件文件定位无效。",
            code="product_attachment_object_name_invalid",
        )
    return str(path)


def _ensure_private_object_exists(*, storage, attachment, object_name):
    """在生成签名或打开文件前确认私有对象仍然存在。"""
    try:
        object_exists = storage.exists(object_name)
    except Exception as exc:
        logger.exception(
            "商品附件私有对象检查失败，attachment_id=%s",
            attachment.pk,
        )
        raise ProductAttachmentAccessError(
            "商品附件暂时无法访问。",
            code="product_attachment_access_unavailable",
        ) from exc

    if not object_exists:
        raise ProductAttachmentAccessError(
            "商品附件文件不存在。",
            code="product_attachment_file_missing",
        )


def _open_protected_local_file(*, storage, attachment, object_name):
    """为不支持签名地址的私有后端打开受保护文件流。"""
    try:
        stored_file = storage.open(object_name, mode="rb")
    except FileNotFoundError as exc:
        raise ProductAttachmentAccessError(
            "商品附件文件不存在。",
            code="product_attachment_file_missing",
        ) from exc
    except Exception as exc:
        logger.exception(
            "商品附件私有文件打开失败，attachment_id=%s",
            attachment.pk,
        )
        raise ProductAttachmentAccessError(
            "商品附件暂时无法访问。",
            code="product_attachment_access_unavailable",
        ) from exc

    return ProductAttachmentAccessResult(
        attachment_id=attachment.pk,
        product_id=attachment.product_id,
        source_type=attachment.source_type,
        attachment_type=attachment.attachment_type,
        attachment_name=attachment.name,
        access_type=ProductAttachmentAccessType.LOCAL_FILE,
        file=stored_file,
        download_name=attachment.original_filename,
        mime_type=attachment.mime_type,
        file_size=attachment.file_size,
    )
