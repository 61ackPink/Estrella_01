"""
-*- coding: utf-8 -*-
@File  : tag_service.py
@Author: 61ackPink
@Time  : 2026/11/20
@Desc  : 商品标签创建、修改和删除服务
"""

from django.db import IntegrityError, transaction

from apps.audit.services import create_operation_log
from apps.products.exceptions import ProductTagManageError
from apps.products.models import ProductTag, ProductTagRelation
from common.database import is_unique_constraint_violation


@transaction.atomic
def create_product_tag(
    *,
    name,
    description="",
    is_active=True,
    operator,
    audit_context=None,
):
    """创建商品标签。"""
    tag = ProductTag(
        name=name,
        description=description,
        is_active=is_active,
    )
    tag.full_clean()
    _save_tag(tag)

    create_operation_log(
        operator=operator,
        module="products",
        action="product_tags.create",
        action_name="创建商品标签",
        target_type="product_tag",
        target_id=tag.pk,
        target_name=tag.name,
        changes={
            "tag": {
                "after": _build_tag_snapshot(tag),
            },
        },
        audit_context=audit_context,
    )

    return tag


@transaction.atomic
def update_product_tag(
    *,
    tag_id,
    operator,
    audit_context=None,
    **data,
):
    """修改商品标签。"""
    tag = _get_locked_tag(tag_id)
    old_snapshot = _build_tag_snapshot(tag)
    update_fields = []

    for field, value in data.items():
        if getattr(tag, field) != value:
            setattr(tag, field, value)
            update_fields.append(field)

    if not update_fields:
        raise ProductTagManageError(
            "标签信息没有变化。",
            code="product_tag_not_changed",
        )

    tag.full_clean()
    changed_fields = list(update_fields)
    update_fields.append("updated_at")
    _save_tag(tag, update_fields=update_fields)

    changes = {
        field: {
            "before": old_snapshot[field],
            "after": getattr(tag, field),
        }
        for field in changed_fields
    }
    create_operation_log(
        operator=operator,
        module="products",
        action="product_tags.update",
        action_name="修改商品标签",
        target_type="product_tag",
        target_id=tag.pk,
        target_name=tag.name,
        changes=changes,
        audit_context=audit_context,
    )

    return tag


@transaction.atomic
def delete_product_tag(
    *,
    tag_id,
    operator,
    audit_context=None,
):
    """删除标签及其商品关系，不删除商品。"""
    tag = _get_locked_tag(tag_id)
    tag_snapshot = _build_tag_snapshot(tag)
    affected_count = ProductTagRelation.objects.filter(
        tag=tag,
    ).values("product_id").distinct().count()

    # ProductTagRelation 对标签使用 CASCADE，删除标签只会解除关系。
    tag.delete()

    create_operation_log(
        operator=operator,
        module="products",
        action="product_tags.delete",
        action_name="删除商品标签",
        target_type="product_tag",
        target_id=tag_snapshot["id"],
        target_name=tag_snapshot["name"],
        changes={
            "tag": {
                "before": tag_snapshot,
            },
            "affected_product_count": affected_count,
        },
        audit_context=audit_context,
    )

    return affected_count


def _get_locked_tag(tag_id):
    """锁定标签，避免并发修改或删除。"""
    try:
        return ProductTag.objects.select_for_update().get(pk=tag_id)
    except ProductTag.DoesNotExist as exc:
        raise ProductTagManageError(
            "商品标签不存在。",
            code="product_tag_not_found",
        ) from exc


def _build_tag_snapshot(tag):
    """整理标签日志快照。"""
    return {
        "id": tag.pk,
        "name": tag.name,
        "description": tag.description,
        "is_active": tag.is_active,
    }


def _save_tag(tag, **save_kwargs):
    """保存标签，并只转换已确认的并发名称冲突。"""
    try:
        with transaction.atomic():
            tag.save(**save_kwargs)
    except IntegrityError as exc:
        if not is_unique_constraint_violation(exc):
            raise

        if ProductTag.objects.exclude(pk=tag.pk).filter(
            name__iexact=tag.name,
        ).exists():
            raise ProductTagManageError(
                "这个标签名称已经被使用。",
                code="product_tag_name_conflict",
            ) from exc

        raise
