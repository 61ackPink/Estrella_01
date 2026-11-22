"""
-*- coding: utf-8 -*-
@File  : product_attachment_service.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品实际文件和外部链接附件创建服务
"""

from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.core.validators import URLValidator
from django.db import transaction
from django.utils import timezone

from apps.audit.services import create_operation_log
from apps.products.constants import PRODUCT_ATTACHMENT_MAX_COUNT
from apps.products.exceptions import (
    ProductAttachmentManageError,
    ProductAttachmentStorageError,
)
from apps.products.models import Product, ProductAttachment
from apps.products.services.product_attachment_file_service import (
    validate_product_attachment_file,
)
from common.storage import (
    PRIVATE_MEDIA_STORAGE_ALIAS,
    build_uuid_storage_path,
    delete_storage_object_safely,
    get_private_media_storage,
)


_HTTP_URL_VALIDATOR = URLValidator(schemes=["http", "https"])


def create_product_file_attachment(
    *,
    product_id,
    uploaded_file,
    attachment_type,
    name,
    notes="",
    operator,
    audit_context=None,
):
    """保存私有文件并原子创建商品附件记录和操作日志。"""
    metadata = validate_product_attachment_file(uploaded_file)
    normalized_fields = _normalize_common_fields(
        attachment_type=attachment_type,
        name=name,
        notes=notes,
    )
    current_time = timezone.now()
    requested_object_name = build_uuid_storage_path(
        current_time.strftime("products/attachments/%Y/%m"),
        f"attachment{metadata.extension}",
    )
    cleanup_object_name = requested_object_name
    storage_write_attempted = False
    try:
        storage = get_private_media_storage()
    except ImproperlyConfigured as exc:
        raise ProductAttachmentStorageError() from exc

    try:
        with transaction.atomic():
            product = _get_locked_product(product_id)
            _validate_attachment_capacity(product)
            uploaded_file.seek(0)
            storage_write_attempted = True
            try:
                cleanup_object_name = storage.save(
                    requested_object_name,
                    uploaded_file,
                )
            except Exception as exc:
                raise ProductAttachmentStorageError() from exc
            attachment = ProductAttachment(
                product=product,
                source_type=ProductAttachment.SourceType.FILE,
                object_name=cleanup_object_name,
                original_filename=metadata.original_filename,
                mime_type=metadata.mime_type,
                file_size=metadata.file_size,
                created_by=operator,
                updated_by=operator,
                **normalized_fields,
            )
            attachment.full_clean()
            attachment.save()
            _finish_attachment_creation(
                attachment=attachment,
                product=product,
                operator=operator,
                audit_context=audit_context,
            )
    except Exception:
        # 对象存储不参与数据库事务；数据库或日志失败时补偿删除新对象。
        if storage_write_attempted:
            delete_storage_object_safely(
                PRIVATE_MEDIA_STORAGE_ALIAS,
                cleanup_object_name,
            )
        raise

    return attachment


def create_product_external_attachment(
    *,
    product_id,
    external_url,
    attachment_type,
    name,
    notes="",
    operator,
    audit_context=None,
):
    """原子创建 HTTP/HTTPS 外部链接附件和操作日志。"""
    normalized_fields = _normalize_common_fields(
        attachment_type=attachment_type,
        name=name,
        notes=notes,
    )
    normalized_url = str(external_url or "").strip()
    _validate_external_url(normalized_url)

    with transaction.atomic():
        product = _get_locked_product(product_id)
        _validate_attachment_capacity(product)
        attachment = ProductAttachment(
            product=product,
            source_type=ProductAttachment.SourceType.EXTERNAL_URL,
            external_url=normalized_url,
            created_by=operator,
            updated_by=operator,
            **normalized_fields,
        )
        attachment.full_clean()
        attachment.save()
        _finish_attachment_creation(
            attachment=attachment,
            product=product,
            operator=operator,
            audit_context=audit_context,
        )

    return attachment


def _normalize_common_fields(*, attachment_type, name, notes):
    """校验并清理两种附件共享的输入字段。"""
    normalized_name = str(name or "").strip()
    normalized_notes = str(notes or "").strip()

    if not normalized_name:
        raise ProductAttachmentManageError(
            "附件名称不能为空。",
            code="product_attachment_name_required",
        )

    if len(normalized_name) > 255:
        raise ProductAttachmentManageError(
            "附件名称不能超过 255 个字符。",
            code="product_attachment_name_too_long",
        )

    if attachment_type not in ProductAttachment.AttachmentType.values:
        raise ProductAttachmentManageError(
            "附件类型无效。",
            code="product_attachment_type_invalid",
        )

    return {
        "attachment_type": attachment_type,
        "name": normalized_name,
        "notes": normalized_notes,
    }


def _validate_external_url(external_url):
    """外部附件只接收长度合法的 HTTP/HTTPS 地址。"""
    if not external_url or len(external_url) > 1000:
        raise ProductAttachmentManageError(
            "外部链接无效。",
            code="product_attachment_external_url_invalid",
        )

    try:
        _HTTP_URL_VALIDATOR(external_url)
    except ValidationError as exc:
        raise ProductAttachmentManageError(
            "外部链接只支持有效的 HTTP/HTTPS 地址。",
            code="product_attachment_external_url_invalid",
        ) from exc


def _get_locked_product(product_id):
    """锁定商品，串行化附件数量检查、创建和商品更新时间。"""
    try:
        return Product.objects.select_for_update().get(pk=product_id)
    except Product.DoesNotExist as exc:
        raise ProductAttachmentManageError(
            "商品不存在。",
            code="product_not_found",
        ) from exc


def _validate_attachment_capacity(product):
    """单个商品的附件总数不能超过已确认上限。"""
    if product.attachments.count() >= PRODUCT_ATTACHMENT_MAX_COUNT:
        raise ProductAttachmentManageError(
            "每个商品最多保存 100 个附件。",
            code="product_attachment_limit_exceeded",
        )


def _finish_attachment_creation(
    *,
    attachment,
    product,
    operator,
    audit_context,
):
    """更新商品修改人并写入不包含对象键和完整外链的日志。"""
    product.updated_by = operator
    product.save(update_fields=["updated_by", "updated_at"])

    create_operation_log(
        operator=operator,
        module="products",
        action="product_attachments.create",
        action_name="新增商品附件",
        target_type="product_attachment",
        target_id=attachment.pk,
        target_name=attachment.name,
        changes={
            "product_id": product.pk,
            "source_type": attachment.source_type,
            "attachment_type": attachment.attachment_type,
            "original_filename": attachment.original_filename,
            "file_size": attachment.file_size,
        },
        audit_context=audit_context,
    )
