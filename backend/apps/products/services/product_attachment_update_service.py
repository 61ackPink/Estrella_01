"""
-*- coding: utf-8 -*-
@File  : product_attachment_update_service.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品附件展示信息修改与脱敏日志服务
"""

from django.db import transaction

from apps.audit.services import create_operation_log
from apps.products.exceptions import ProductAttachmentManageError
from apps.products.models import Product, ProductAttachment


_UPDATABLE_FIELDS = (
    "attachment_type",
    "name",
    "notes",
)


@transaction.atomic
def update_product_attachment_info(
    *,
    product_id,
    attachment_id,
    operator,
    audit_context=None,
    **data,
):
    """局部修改附件展示信息，不改变来源或文件定位。"""
    unsupported_fields = sorted(set(data) - set(_UPDATABLE_FIELDS))
    if unsupported_fields:
        raise ProductAttachmentManageError(
            "商品附件包含不支持修改的字段。",
            code="product_attachment_update_fields_invalid",
            details={"unsupported_fields": unsupported_fields},
        )

    if not data:
        raise ProductAttachmentManageError(
            "请至少提交一个商品附件修改字段。",
            code="product_attachment_update_empty",
        )

    product = _get_locked_product(product_id)
    attachment = _get_locked_attachment(
        product_id=product.pk,
        attachment_id=attachment_id,
    )
    old_name = attachment.name
    old_attachment_type = attachment.attachment_type
    changed_fields = []

    for field in _UPDATABLE_FIELDS:
        if field not in data:
            continue

        value = _normalize_attachment_value(field, data[field])
        if getattr(attachment, field) == value:
            continue

        setattr(attachment, field, value)
        changed_fields.append(field)

    if not changed_fields:
        raise ProductAttachmentManageError(
            "商品附件信息没有变化。",
            code="product_attachment_not_changed",
        )

    attachment.updated_by = operator
    attachment.full_clean()
    attachment.save(
        update_fields=[*changed_fields, "updated_by", "updated_at"],
    )

    product.updated_by = operator
    product.save(update_fields=["updated_by", "updated_at"])

    changes = {}
    if "name" in changed_fields:
        changes["name"] = {
            "before": old_name,
            "after": attachment.name,
        }
    if "attachment_type" in changed_fields:
        changes["attachment_type"] = {
            "before": old_attachment_type,
            "after": attachment.attachment_type,
        }
    if "notes" in changed_fields:
        changes["notes_changed"] = True

    create_operation_log(
        operator=operator,
        module="products",
        action="product_attachments.update",
        action_name="修改商品附件",
        target_type="product_attachment",
        target_id=attachment.pk,
        target_name=attachment.name,
        changes=changes,
        audit_context=audit_context,
    )

    return attachment


def _get_locked_product(product_id):
    """锁定商品，统一附件维护和商品更新时间。"""
    try:
        return Product.objects.select_for_update().get(pk=product_id)
    except Product.DoesNotExist as exc:
        raise ProductAttachmentManageError(
            "商品不存在。",
            code="product_not_found",
        ) from exc


def _get_locked_attachment(*, product_id, attachment_id):
    """锁定路径商品下的附件，避免跨商品修改。"""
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


def _normalize_attachment_value(field, value):
    """校验并统一附件展示字段。"""
    if field == "attachment_type":
        if value not in ProductAttachment.AttachmentType.values:
            raise ProductAttachmentManageError(
                "附件类型无效。",
                code="product_attachment_type_invalid",
            )
        return value

    normalized_value = str(value or "").strip()
    if field == "name":
        if not normalized_value:
            raise ProductAttachmentManageError(
                "附件名称不能为空。",
                code="product_attachment_name_required",
            )
        if len(normalized_value) > 255:
            raise ProductAttachmentManageError(
                "附件名称不能超过 255 个字符。",
                code="product_attachment_name_too_long",
            )

    return normalized_value
