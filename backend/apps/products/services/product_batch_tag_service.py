"""
-*- coding: utf-8 -*-
@File  : product_batch_tag_service.py
@Author: 61ackPink
@Time  : 2026/11/21
@Desc  : 商品批量标签添加、移除和单项结果整理服务
"""

from django.db import transaction

from apps.audit.models import OperationLog
from apps.audit.services import create_operation_log
from apps.products.exceptions import ProductManageError
from apps.products.models import Product, ProductTag, ProductTagRelation


class ProductTagBatchOperation:
    """商品批量标签支持的操作类型。"""

    ADD = "add"
    REMOVE = "remove"


@transaction.atomic
def update_product_tags_batch(
    *,
    product_ids,
    operation,
    tag_ids,
    operator,
    audit_context,
):
    """逐项添加或移除标签，业务失败不影响同批其他商品。"""
    tags = _get_locked_target_tags(
        tag_ids=tag_ids,
        operation=operation,
    )
    results = []
    success_count = 0

    for product_id in product_ids:
        try:
            # 内层 atomic 为当前商品创建保存点；业务拒绝只回滚当前商品，
            # 未预期异常继续抛出并回滚整个批次，避免留下无完整响应的半批数据。
            _update_product_tags(
                product_id=product_id,
                operation=operation,
                tags=tags,
                operator=operator,
                audit_context=audit_context,
            )
        except ProductManageError as exc:
            _record_batch_tag_failure(
                product_id=product_id,
                operation=operation,
                tag_ids=tag_ids,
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
                "message": "商品标签修改成功。",
                "details": {},
            }
        )

    return {
        "batch_id": audit_context["batch_id"],
        "operation": operation,
        "tag_ids": tag_ids,
        "requested_count": len(product_ids),
        "success_count": success_count,
        "failed_count": len(product_ids) - success_count,
        "results": results,
    }


@transaction.atomic
def _update_product_tags(
    *,
    product_id,
    operation,
    tags,
    operator,
    audit_context,
):
    """锁定一个商品并原子更新其标签集合。"""
    product = _get_locked_product(product_id)
    old_relations = list(
        ProductTagRelation.objects.select_for_update()
        .select_related("tag")
        .filter(product=product)
        .order_by("tag__name", "tag_id")
    )
    old_tag_ids = {relation.tag_id for relation in old_relations}
    target_tag_ids = {tag.pk for tag in tags}

    if operation == ProductTagBatchOperation.ADD:
        new_tags = [
            *[relation.tag for relation in old_relations],
            *[tag for tag in tags if tag.pk not in old_tag_ids],
        ]
    else:
        new_tags = [
            relation.tag
            for relation in old_relations
            if relation.tag_id not in target_tag_ids
        ]

    new_tags = sorted(new_tags, key=lambda tag: (tag.name, tag.pk))
    if {tag.pk for tag in new_tags} == old_tag_ids:
        raise ProductManageError(
            "商品标签没有变化。",
            code="product_tags_not_changed",
        )

    ProductTagRelation.objects.filter(product=product).delete()
    ProductTagRelation.objects.bulk_create(
        [
            ProductTagRelation(product=product, tag=tag)
            for tag in new_tags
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
            "batch_tag_operation": operation,
            "tags": {
                "before": _build_relation_snapshot(old_relations),
                "after": _build_tag_snapshot(new_tags),
            },
        },
        audit_context=audit_context,
    )


def _get_locked_target_tags(*, tag_ids, operation):
    """锁定目标标签；添加要求启用，移除允许清理已停用标签。"""
    queryset = ProductTag.objects.select_for_update().filter(pk__in=tag_ids)
    if operation == ProductTagBatchOperation.ADD:
        queryset = queryset.filter(is_active=True)

    tag_map = {tag.pk: tag for tag in queryset}
    invalid_ids = [tag_id for tag_id in tag_ids if tag_id not in tag_map]
    if invalid_ids:
        message = (
            "添加的商品标签不存在或已停用。"
            if operation == ProductTagBatchOperation.ADD
            else "移除的商品标签不存在。"
        )
        raise ProductManageError(
            message,
            code="product_tag_unavailable",
            details={"invalid_tag_ids": invalid_ids},
        )

    return [tag_map[tag_id] for tag_id in tag_ids]


def _get_locked_product(product_id):
    """锁定并返回当前批次中的单个商品。"""
    try:
        return Product.objects.select_for_update().get(pk=product_id)
    except Product.DoesNotExist as exc:
        raise ProductManageError(
            "商品不存在。",
            code="product_not_found",
        ) from exc


def _build_relation_snapshot(relations):
    """按稳定名称顺序整理原标签关系日志快照。"""
    return [
        {"id": relation.tag_id, "name": relation.tag.name}
        for relation in relations
    ]


def _build_tag_snapshot(tags):
    """按稳定名称顺序整理新标签关系日志快照。"""
    return [{"id": tag.pk, "name": tag.name} for tag in tags]


def _record_batch_tag_failure(
    *,
    product_id,
    operation,
    tag_ids,
    operator,
    failure,
    audit_context,
):
    """为每个商品标签业务失败写入可折叠的批次日志。"""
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
            "batch_tag_operation": operation,
            "attempted_tag_ids": tag_ids,
        },
        result=OperationLog.Result.FAILED,
        failure_code=failure.code,
        failure_message=failure.message,
        audit_context=audit_context,
    )
