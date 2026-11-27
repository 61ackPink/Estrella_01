"""
-*- coding: utf-8 -*-
@File  : product_attachment_delete_service.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品附件删除、审计快照和私有对象清理服务
"""

from pathlib import PurePosixPath

from django.db import transaction

from apps.audit.services import create_operation_log
from apps.products.exceptions import ProductAttachmentManageError
from apps.products.models import Product, ProductAttachment
from common.storage import (
    PRIVATE_MEDIA_STORAGE_ALIAS,
    delete_storage_object_safely,
)


@transaction.atomic
def delete_product_attachment(
    *,
    product_id,
    attachment_id,
    operator,
    audit_context=None,
):
    """删除商品内附件，并在事务提交后清理实际文件。"""
    product = _get_locked_product(product_id)
    attachment = _get_locked_attachment(
        product_id=product.pk,
        attachment_id=attachment_id,
    )
    snapshot = _build_attachment_delete_snapshot(attachment)
    target_name = attachment.name
    object_name = get_product_attachment_cleanup_object_name(attachment)

    attachment.delete()

    product.updated_by = operator
    product.save(update_fields=["updated_by", "updated_at"])

    create_operation_log(
        operator=operator,
        module="products",
        action="product_attachments.delete",
        action_name="删除商品附件",
        target_type="product_attachment",
        target_id=snapshot["id"],
        target_name=target_name,
        changes={"product_attachment": {"before": snapshot}},
        audit_context=audit_context,
    )

    if object_name:
        transaction.on_commit(
            lambda: delete_storage_object_safely(
                PRIVATE_MEDIA_STORAGE_ALIAS,
                object_name,
            )
        )

    return snapshot


def _get_locked_product(product_id):
    """锁定商品，统一附件维护与商品更新时间。"""
    try:
        return Product.objects.select_for_update().get(pk=product_id)
    except Product.DoesNotExist as exc:
        raise ProductAttachmentManageError(
            "商品不存在。",
            code="product_not_found",
        ) from exc


def _get_locked_attachment(*, product_id, attachment_id):
    """锁定路径商品下的附件，阻止跨商品删除。"""
    try:
        return ProductAttachment.objects.select_for_update().get(
            pk=attachment_id,
            product_id=product_id,
        )
    except ProductAttachment.DoesNotExist as exc:
        raise ProductAttachmentManageError(
            "商品附件不存在。",
            code="product_attachment_not_found",
        ) from exc


def _build_attachment_delete_snapshot(attachment):
    """构建不含对象键、完整外链和备注的删除前快照。"""
    return {
        "id": attachment.pk,
        "product_id": attachment.product_id,
        "source_type": attachment.source_type,
        "attachment_type": attachment.attachment_type,
        "name": attachment.name,
        "original_filename": attachment.original_filename,
        "file_size": attachment.file_size,
        "has_external_url": bool(attachment.external_url),
    }


def get_product_attachment_cleanup_object_name(attachment):
    """只允许清理商品附件命名空间内的合法私有对象。"""
    if attachment.source_type == ProductAttachment.SourceType.EXTERNAL_URL:
        return ""

    if attachment.source_type != ProductAttachment.SourceType.FILE:
        raise ProductAttachmentManageError(
            "商品附件来源无效。",
            code="product_attachment_source_invalid",
        )

    value = str(attachment.object_name or "").strip().replace("\\", "/")
    path = PurePosixPath(value)
    if (
        not value
        or value.endswith("/")
        or path.is_absolute()
        or ".." in path.parts
        or not value.startswith("products/attachments/")
    ):
        raise ProductAttachmentManageError(
            "商品附件文件定位无效。",
            code="product_attachment_object_name_invalid",
        )

    return str(path)
