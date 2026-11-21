"""
-*- coding: utf-8 -*-
@File  : product_batch_category_service.py
@Author: 61ackPink
@Time  : 2026/11/21
@Desc  : 商品批量分类添加、移除和单项结果整理服务
"""

from django.db import transaction

from apps.audit.models import OperationLog
from apps.audit.services import create_operation_log
from apps.products.exceptions import ProductManageError
from apps.products.models import (
    Product,
    ProductCategory,
    ProductCategoryRelation,
)
from apps.products.models.category import UNCATEGORIZED_CATEGORY_CODE


class ProductCategoryBatchOperation:
    """商品批量分类支持的操作类型。"""

    ADD = "add"
    REMOVE = "remove"


@transaction.atomic
def update_product_categories_batch(
    *,
    product_ids,
    operation,
    category_ids,
    operator,
    audit_context,
):
    """逐项添加或移除分类，业务失败不影响同批其他商品。"""
    categories = _get_locked_target_categories(
        category_ids=category_ids,
        operation=operation,
    )
    results = []
    success_count = 0

    for product_id in product_ids:
        try:
            # 内层 atomic 为当前商品创建保存点；业务拒绝只回滚当前商品，
            # 未预期异常继续抛出并回滚整个批次，避免留下无完整响应的半批数据。
            _update_product_categories(
                product_id=product_id,
                operation=operation,
                categories=categories,
                operator=operator,
                audit_context=audit_context,
            )
        except ProductManageError as exc:
            _record_batch_category_failure(
                product_id=product_id,
                operation=operation,
                category_ids=category_ids,
                operator=operator,
                failure=exc,
                audit_context=audit_context,
            )
            results.append(
                {
                    "product_id": product_id,
                    "result": OperationLog.Result.FAILED,
                    "code": exc.code,
                    "message": exc.message,
                    "details": exc.details,
                }
            )
            continue

        success_count += 1
        results.append(
            {
                "product_id": product_id,
                "result": OperationLog.Result.SUCCESS,
                "code": "",
                "message": "商品分类修改成功。",
                "details": {},
            }
        )

    return {
        "batch_id": audit_context["batch_id"],
        "operation": operation,
        "category_ids": category_ids,
        "requested_count": len(product_ids),
        "success_count": success_count,
        "failed_count": len(product_ids) - success_count,
        "results": results,
    }


@transaction.atomic
def _update_product_categories(
    *,
    product_id,
    operation,
    categories,
    operator,
    audit_context,
):
    """锁定一个商品并原子更新其有序分类关系。"""
    product = _get_locked_product(product_id)
    old_relations = list(
        ProductCategoryRelation.objects.select_for_update()
        .select_related("category")
        .filter(product=product)
        .order_by("sort_order", "id")
    )
    old_category_ids = [relation.category_id for relation in old_relations]
    target_category_ids = {category.pk for category in categories}

    if operation == ProductCategoryBatchOperation.ADD:
        new_categories = _build_added_categories(
            old_relations=old_relations,
            categories=categories,
        )
    else:
        new_categories = [
            relation.category
            for relation in old_relations
            if relation.category_id not in target_category_ids
        ]
        if not new_categories:
            new_categories = [_get_locked_uncategorized_category()]

    new_category_ids = [category.pk for category in new_categories]
    if new_category_ids == old_category_ids:
        raise ProductManageError(
            "商品分类没有变化。",
            code="product_categories_not_changed",
        )

    ProductCategoryRelation.objects.filter(product=product).delete()
    ProductCategoryRelation.objects.bulk_create(
        [
            ProductCategoryRelation(
                product=product,
                category=category,
                sort_order=sort_order,
            )
            for sort_order, category in enumerate(new_categories)
        ]
    )
    product.updated_by = operator
    product.save(update_fields=["updated_by", "updated_at"])

    create_operation_log(
        operator=operator,
        module="products",
        action="products.update",
        action_name="修改商品",
        target_type="product",
        target_id=product.pk,
        target_name=product.sku or product.name_zh or f"商品 {product.pk}",
        changes={
            "batch_category_operation": operation,
            "categories": {
                "before": _build_relation_snapshot(old_relations),
                "after": _build_category_snapshot(new_categories),
            },
        },
        audit_context=audit_context,
    )


def _build_added_categories(*, old_relations, categories):
    """保留已有普通分类顺序，将本次新增分类按提交顺序追加。"""
    existing_categories = [
        relation.category
        for relation in old_relations
        if relation.category.code != UNCATEGORIZED_CATEGORY_CODE
    ]
    existing_ids = {category.pk for category in existing_categories}
    return [
        *existing_categories,
        *[
            category
            for category in categories
            if category.pk not in existing_ids
        ],
    ]


def _get_locked_target_categories(*, category_ids, operation):
    """锁定批量目标分类；添加要求启用，移除允许清理已停用分类。"""
    queryset = ProductCategory.objects.select_for_update().filter(
        pk__in=category_ids,
        is_system=False,
    )
    if operation == ProductCategoryBatchOperation.ADD:
        queryset = queryset.filter(is_active=True)

    category_map = {category.pk: category for category in queryset}
    invalid_ids = [
        category_id
        for category_id in category_ids
        if category_id not in category_map
    ]
    if invalid_ids:
        message = (
            "添加的商品分类不存在、已停用或属于系统分类。"
            if operation == ProductCategoryBatchOperation.ADD
            else "移除的商品分类不存在或属于系统分类。"
        )
        raise ProductManageError(
            message,
            code="product_category_unavailable",
            details={"invalid_category_ids": invalid_ids},
        )

    return [category_map[category_id] for category_id in category_ids]


def _get_locked_product(product_id):
    """锁定并返回当前批次中的单个商品。"""
    try:
        return Product.objects.select_for_update().get(pk=product_id)
    except Product.DoesNotExist as exc:
        raise ProductManageError(
            "商品不存在。",
            code="product_not_found",
        ) from exc


def _get_locked_uncategorized_category():
    """移除最后一个分类时锁定并返回系统“未分类”。"""
    try:
        return ProductCategory.objects.select_for_update().get(
            code=UNCATEGORIZED_CATEGORY_CODE,
            is_system=True,
            is_active=True,
        )
    except ProductCategory.DoesNotExist as exc:
        raise ProductManageError(
            "系统“未分类”不存在或已失效。",
            code="uncategorized_category_unavailable",
        ) from exc


def _build_relation_snapshot(relations):
    """按原商品内顺序整理分类关系日志快照。"""
    return [
        {
            "id": relation.category_id,
            "name": relation.category.name,
            "sort_order": relation.sort_order,
        }
        for relation in relations
    ]


def _build_category_snapshot(categories):
    """按新商品内顺序整理分类关系日志快照。"""
    return [
        {
            "id": category.pk,
            "name": category.name,
            "sort_order": sort_order,
        }
        for sort_order, category in enumerate(categories)
    ]


def _record_batch_category_failure(
    *,
    product_id,
    operation,
    category_ids,
    operator,
    failure,
    audit_context,
):
    """为每个商品分类业务失败写入可折叠的批次日志。"""
    product = Product.objects.filter(pk=product_id).only(
        "id",
        "sku",
        "name_zh",
    ).first()
    target_name = ""
    if product:
        target_name = product.sku or product.name_zh or f"商品 {product.pk}"

    create_operation_log(
        operator=operator,
        module="products",
        action="products.update",
        action_name="修改商品",
        target_type="product",
        target_id=product_id,
        target_name=target_name,
        changes={
            "batch_category_operation": operation,
            "attempted_category_ids": category_ids,
        },
        result=OperationLog.Result.FAILED,
        failure_code=failure.code,
        failure_message=failure.message,
        audit_context=audit_context,
    )
