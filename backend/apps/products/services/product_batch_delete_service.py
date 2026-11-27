"""
-*- coding: utf-8 -*-
@File  : product_batch_delete_service.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品批量安全删除和单项结果整理服务
"""

from django.db import transaction

from apps.audit.models import OperationLog
from apps.audit.services import create_operation_log
from apps.products.exceptions import ProductManageError
from apps.products.models import Product
from apps.products.services.product_delete_service import delete_product


@transaction.atomic
def delete_products_batch(
    *,
    product_ids,
    operator,
    audit_context,
):
    """逐项安全删除商品，业务失败不影响同批其他商品。"""
    results = []
    success_count = 0

    for product_id in product_ids:
        try:
            # delete_product 自带 atomic；嵌套调用会为当前商品创建保存点。
            # 预期关联保护只回滚当前商品，未预期异常继续抛出并回滚整个批次。
            delete_product(
                product_id=product_id,
                operator=operator,
                audit_context=audit_context,
            )
        except ProductManageError as exc:
            _record_batch_delete_failure(
                product_id=product_id,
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
                "message": "商品删除成功。",
                "details": {},
            }
        )

    return {
        "batch_id": audit_context["batch_id"],
        "requested_count": len(product_ids),
        "success_count": success_count,
        "failed_count": len(product_ids) - success_count,
        "results": results,
    }


def _record_batch_delete_failure(
    *,
    product_id,
    operator,
    failure,
    audit_context,
):
    """为每个删除业务失败项写入可折叠的批次日志。"""
    product = Product.objects.filter(pk=product_id).only(
        "id",
        "sku",
        "name_zh",
        "status",
    ).first()
    changes = {"attempted_product_id": product_id}
    target_name = ""
    if product:
        changes["attempted_status"] = product.status
        target_name = product.sku or product.name_zh or f"商品 {product.pk}"

    create_operation_log(
        operator=operator,
        module="products",
        action="products.delete",
        action_name="删除商品",
        target_type="product",
        target_id=product_id,
        target_name=target_name,
        changes=changes,
        result=OperationLog.Result.FAILED,
        failure_code=failure.code,
        failure_message=failure.message,
        audit_context=audit_context,
    )
