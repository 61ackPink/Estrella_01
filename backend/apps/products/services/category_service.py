"""
-*- coding: utf-8 -*-
@File  : category_service.py
@Author: 61ackPink
@Time  : 2026/11/20
@Desc  : 商品分类创建、修改和受控删除服务
"""

from django.db import IntegrityError, transaction

from apps.audit.services import create_operation_log
from apps.products.exceptions import ProductCategoryManageError
from apps.products.models import (
    Product,
    ProductCategory,
    ProductCategoryRelation,
)
from apps.products.models.category import (
    UNCATEGORIZED_CATEGORY_CODE,
)
from common.database import is_unique_constraint_violation


@transaction.atomic
def create_product_category(
    *,
    name,
    description="",
    sort_order=0,
    is_active=True,
    operator,
    audit_context=None,
):
    """创建普通商品分类。"""
    category = ProductCategory(
        name=name,
        description=description,
        sort_order=sort_order,
        is_active=is_active,
        is_system=False,
    )
    category.full_clean()
    _save_category(category)

    create_operation_log(
        operator=operator,
        module="products",
        action="product_categories.create",
        action_name="创建商品分类",
        target_type="product_category",
        target_id=category.pk,
        target_name=category.name,
        changes={
            "category": {
                "after": _build_category_snapshot(category),
            },
        },
        audit_context=audit_context,
    )

    return category


@transaction.atomic
def update_product_category(
    *,
    category_id,
    operator,
    audit_context=None,
    **data,
):
    """修改分类；系统“未分类”不能改名或停用。"""
    category = _get_locked_category(category_id)

    if category.is_system:
        if "name" in data and data["name"] != category.name:
            raise ProductCategoryManageError(
                "系统分类不能修改名称。",
                code="system_category_name_protected",
            )

        if data.get("is_active") is False:
            raise ProductCategoryManageError(
                "系统分类不能停用。",
                code="system_category_status_protected",
            )

    old_snapshot = _build_category_snapshot(category)
    update_fields = []

    for field, value in data.items():
        if getattr(category, field) != value:
            setattr(category, field, value)
            update_fields.append(field)

    if not update_fields:
        raise ProductCategoryManageError(
            "分类信息没有变化。",
            code="product_category_not_changed",
        )

    category.full_clean()
    changed_fields = list(update_fields)
    update_fields.append("updated_at")
    _save_category(category, update_fields=update_fields)

    changes = {
        field: {
            "before": old_snapshot[field],
            "after": getattr(category, field),
        }
        for field in changed_fields
    }
    create_operation_log(
        operator=operator,
        module="products",
        action="product_categories.update",
        action_name="修改商品分类",
        target_type="product_category",
        target_id=category.pk,
        target_name=category.name,
        changes=changes,
        audit_context=audit_context,
    )

    return category


@transaction.atomic
def delete_product_category(
    *,
    category_id,
    operator,
    audit_context=None,
):
    """删除普通分类，并为受影响商品递补主分类或回退未分类。"""
    category = _get_locked_category(category_id)

    if category.is_system:
        raise ProductCategoryManageError(
            "系统分类不能删除。",
            code="system_category_delete_protected",
        )

    category_snapshot = _build_category_snapshot(category)
    affected_product_ids = list(
        ProductCategoryRelation.objects.select_for_update()
        .filter(category=category)
        .order_by("product_id")
        .values_list("product_id", flat=True)
        .distinct()
    )

    # 锁定商品，保证分类删除和其他商品分类修改不会同时覆盖排序结果。
    if affected_product_ids:
        list(
            Product.objects.select_for_update()
            .filter(pk__in=affected_product_ids)
            .values_list("pk", flat=True)
        )

    ProductCategoryRelation.objects.filter(category=category).delete()
    fallback_category = _get_uncategorized_category()

    for product_id in affected_product_ids:
        remaining_relations = list(
            ProductCategoryRelation.objects.select_for_update()
            .filter(product_id=product_id)
            .order_by("sort_order", "id")
        )

        if not remaining_relations:
            ProductCategoryRelation.objects.create(
                product_id=product_id,
                category=fallback_category,
                sort_order=0,
            )
            continue

        # 删除主分类或中间分类后，从前往后压缩排序；第一项自然递补为主分类。
        for sort_order, relation in enumerate(remaining_relations):
            if relation.sort_order == sort_order:
                continue

            relation.sort_order = sort_order
            relation.save(update_fields=["sort_order"])

    category.delete()
    affected_count = len(affected_product_ids)

    create_operation_log(
        operator=operator,
        module="products",
        action="product_categories.delete",
        action_name="删除商品分类",
        target_type="product_category",
        target_id=category_snapshot["id"],
        target_name=category_snapshot["name"],
        changes={
            "category": {
                "before": category_snapshot,
            },
            "affected_product_count": affected_count,
        },
        audit_context=audit_context,
    )

    return affected_count


def _get_locked_category(category_id):
    """锁定分类，避免并发修改或删除。"""
    try:
        return ProductCategory.objects.select_for_update().get(
            pk=category_id,
        )
    except ProductCategory.DoesNotExist as exc:
        raise ProductCategoryManageError(
            "商品分类不存在。",
            code="product_category_not_found",
        ) from exc


def _get_uncategorized_category():
    """锁定并返回系统“未分类”。"""
    try:
        return ProductCategory.objects.select_for_update().get(
            code=UNCATEGORIZED_CATEGORY_CODE,
            is_system=True,
            is_active=True,
        )
    except ProductCategory.DoesNotExist as exc:
        raise ProductCategoryManageError(
            "系统“未分类”不存在或已失效。",
            code="uncategorized_category_unavailable",
        ) from exc


def _build_category_snapshot(category):
    """整理分类日志快照。"""
    return {
        "id": category.pk,
        "name": category.name,
        "code": category.code,
        "description": category.description,
        "sort_order": category.sort_order,
        "is_system": category.is_system,
        "is_active": category.is_active,
    }


def _save_category(category, **save_kwargs):
    """保存分类，并只转换已确认的并发名称冲突。"""
    try:
        with transaction.atomic():
            category.save(**save_kwargs)
    except IntegrityError as exc:
        if not is_unique_constraint_violation(exc):
            raise

        if ProductCategory.objects.exclude(pk=category.pk).filter(
            name__iexact=category.name,
        ).exists():
            raise ProductCategoryManageError(
                "这个分类名称已经被使用。",
                code="product_category_name_conflict",
            ) from exc

        raise
