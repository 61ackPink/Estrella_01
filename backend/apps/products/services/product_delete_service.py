"""
-*- coding: utf-8 -*-
@File  : product_delete_service.py
@Author: 61ackPink
@Time  : 2026/11/21
@Desc  : 商品删除、关系快照、附件清理和业务关联保护服务
"""

from django.db import transaction
from django.db.models.deletion import ProtectedError

from apps.audit.services import create_operation_log
from apps.products.exceptions import (
    ProductAttachmentManageError,
    ProductManageError,
)
from apps.products.models import Product, ProductAttachment
from apps.products.services.product_attachment_delete_service import (
    get_product_attachment_cleanup_object_name,
)
from common.storage import (
    PRIVATE_MEDIA_STORAGE_ALIAS,
    delete_storage_object_safely,
)


@transaction.atomic
def delete_product(
    *,
    product_id,
    operator,
    audit_context=None,
):
    """删除没有受保护业务关联的商品并保留审计快照。"""
    product = _get_locked_product(product_id)
    attachments = list(
        ProductAttachment.objects.select_for_update().filter(
            product=product,
        ).order_by("id")
    )
    object_names = _get_attachment_cleanup_object_names(attachments)
    snapshot = _build_product_delete_snapshot(
        product,
        attachment_count=len(attachments),
        file_attachment_count=len(object_names),
    )
    target_name = product.sku or product.name_zh or f"商品 {product.pk}"

    try:
        product.delete()
    except ProtectedError as exc:
        raise ProductManageError(
            "商品存在需要保留的业务关联，不能删除，请改为停用。",
            code="product_has_business_relations",
        ) from exc

    create_operation_log(
        operator=operator,
        module="products",
        action="products.delete",
        action_name="删除商品",
        target_type="product",
        target_id=snapshot["id"],
        target_name=target_name,
        changes={"product": {"before": snapshot}},
        audit_context=audit_context,
    )

    for object_name in object_names:
        transaction.on_commit(
            lambda object_name=object_name: delete_storage_object_safely(
                PRIVATE_MEDIA_STORAGE_ALIAS,
                object_name,
            )
        )

    return snapshot


def _get_locked_product(product_id):
    """锁定需要删除的商品，避免与其他商品写入同时发生。"""
    try:
        return Product.objects.select_for_update().get(pk=product_id)
    except Product.DoesNotExist as exc:
        raise ProductManageError(
            "商品不存在。",
            code="product_not_found",
        ) from exc


def _get_attachment_cleanup_object_names(attachments):
    """取得去重后的合法附件对象键，异常历史数据阻止商品删除。"""
    object_names = []
    try:
        for attachment in attachments:
            object_name = get_product_attachment_cleanup_object_name(
                attachment,
            )
            if object_name:
                object_names.append(object_name)
    except ProductAttachmentManageError as exc:
        raise ProductManageError(
            exc.message,
            code=exc.code,
        ) from exc

    return list(dict.fromkeys(object_names))


def _build_product_delete_snapshot(
    product,
    *,
    attachment_count,
    file_attachment_count,
):
    """删除前保存非敏感识别信息和关系数量。"""
    return {
        "id": product.pk,
        "sku": product.sku,
        "name_zh": product.name_zh,
        "status": product.status,
        "category_count": product.category_relations.count(),
        "tag_count": product.tag_relations.count(),
        "image_count": product.image_relations.count(),
        "attachment_count": attachment_count,
        "file_attachment_count": file_attachment_count,
        "has_sensitive_info": hasattr(product, "sensitive_info"),
    }
