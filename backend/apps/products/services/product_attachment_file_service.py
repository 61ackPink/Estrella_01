"""
-*- coding: utf-8 -*-
@File  : product_attachment_file_service.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品附件上传文件格式与内容校验
"""

from dataclasses import dataclass
from pathlib import PurePosixPath
from zipfile import BadZipFile, ZipFile, is_zipfile

from apps.products.constants import (
    PRODUCT_ATTACHMENT_ALLOWED_EXTENSIONS,
    PRODUCT_ATTACHMENT_MAX_FILE_SIZE,
    PRODUCT_ATTACHMENT_MIME_TYPES,
)
from apps.products.exceptions import ProductAttachmentManageError


@dataclass(frozen=True)
class ProductAttachmentFileMetadata:
    """服务端确认后的附件文件元数据。"""

    original_filename: str
    extension: str
    mime_type: str
    file_size: int


def validate_product_attachment_file(uploaded_file):
    """校验附件大小、扩展名和基本真实内容，返回可信元数据。"""
    if uploaded_file is None:
        raise ProductAttachmentManageError(
            "请选择需要上传的附件文件。",
            code="product_attachment_file_required",
        )

    original_filename = _normalize_original_filename(
        getattr(uploaded_file, "name", ""),
    )
    extension = PurePosixPath(original_filename).suffix.lower()
    file_size = int(getattr(uploaded_file, "size", 0) or 0)

    if not original_filename or not extension:
        raise ProductAttachmentManageError(
            "附件文件名或扩展名无效。",
            code="product_attachment_filename_invalid",
        )

    if extension not in PRODUCT_ATTACHMENT_ALLOWED_EXTENSIONS:
        raise ProductAttachmentManageError(
            "附件只支持 PDF、ZIP、PSD、AI、DOCX 和 XLSX 格式。",
            code="product_attachment_file_type_unsupported",
        )

    if file_size <= 0:
        raise ProductAttachmentManageError(
            "附件文件不能为空。",
            code="product_attachment_file_empty",
        )

    if file_size > PRODUCT_ATTACHMENT_MAX_FILE_SIZE:
        raise ProductAttachmentManageError(
            "附件文件不能超过 100 MB。",
            code="product_attachment_file_too_large",
        )

    detected_mime_type = _detect_file_mime_type(
        uploaded_file,
        extension,
    )
    if not detected_mime_type:
        raise ProductAttachmentManageError(
            "附件文件内容与扩展名不匹配或文件已经损坏。",
            code="product_attachment_file_content_invalid",
        )

    return ProductAttachmentFileMetadata(
        original_filename=original_filename[:255],
        extension=extension,
        mime_type=detected_mime_type,
        file_size=file_size,
    )


def _normalize_original_filename(filename):
    """移除客户端路径，只保留可展示的原始文件名。"""
    normalized_name = str(filename or "").replace("\\", "/")
    return PurePosixPath(normalized_name).name.strip()


def _detect_file_mime_type(uploaded_file, extension):
    """检查最小必要内容，并返回与真实封装一致的 MIME 类型。"""
    original_position = uploaded_file.tell()

    try:
        uploaded_file.seek(0)
        header = uploaded_file.read(16)
        uploaded_file.seek(0)

        if extension == ".pdf":
            return (
                PRODUCT_ATTACHMENT_MIME_TYPES[extension]
                if header.startswith(b"%PDF-")
                else ""
            )

        if extension == ".psd":
            is_photoshop_file = (
                header.startswith(b"8BPS\x00\x01")
                or header.startswith(b"8BPS\x00\x02")
            )
            return (
                PRODUCT_ATTACHMENT_MIME_TYPES[extension]
                if is_photoshop_file
                else ""
            )

        if extension == ".ai":
            if header.startswith(b"%PDF-"):
                return PRODUCT_ATTACHMENT_MIME_TYPES[".pdf"]
            if header.startswith(b"%!PS-Adobe"):
                return PRODUCT_ATTACHMENT_MIME_TYPES[extension]
            return ""

        if extension == ".zip":
            return (
                PRODUCT_ATTACHMENT_MIME_TYPES[extension]
                if is_zipfile(uploaded_file)
                else ""
            )

        if extension == ".docx":
            is_valid_office_file = _zip_has_members(
                uploaded_file,
                "[Content_Types].xml",
                "word/document.xml",
            )
            return (
                PRODUCT_ATTACHMENT_MIME_TYPES[extension]
                if is_valid_office_file
                else ""
            )

        if extension == ".xlsx":
            is_valid_office_file = _zip_has_members(
                uploaded_file,
                "[Content_Types].xml",
                "xl/workbook.xml",
            )
            return (
                PRODUCT_ATTACHMENT_MIME_TYPES[extension]
                if is_valid_office_file
                else ""
            )
    except (BadZipFile, OSError, ValueError):
        return ""
    finally:
        uploaded_file.seek(original_position)

    return ""


def _zip_has_members(uploaded_file, *member_names):
    """不解压文件，只确认 Office Open XML 必需成员存在。"""
    with ZipFile(uploaded_file) as archive:
        for member_name in member_names:
            try:
                archive.getinfo(member_name)
            except KeyError:
                return False

    return True
