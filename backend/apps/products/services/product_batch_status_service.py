"""
-*- coding: utf-8 -*-
@File  : product_batch_status_service.py
@Author: 61ackPink
@Time  : 2026/11/21
@Desc  : 商品批量状态流转和单项结果整理服务
"""

from django.db import transaction

from apps.audit.models import OperationLog
from apps.audit.services import create_operation_log
from apps.products.exceptions import ProductManageError
from apps.products.models import Product
from apps.products.services.product_status_service import (
    change_product_status,
)


@transaction.atomic
def change_product_status_batch(
    *,
    product_ids,
    target_status,
    operator,
    audit_context,
):
    """逐项修改商品状态，保留可追溯的部分成功结果。"""
    results = []
    success_count = 0

    for product_id in product_ids:
        try:
            # change_product_status 自带 atomic；嵌套调用会为当前商品创建保存点。
            # 预期业务失败只回滚当前商品，未预期异常继续抛出并回滚整个批次。
            change_product_status(
                product_id=product_id,
                target_status=target_status,
                operator=operator,
                audit_context=audit_context,
            )
        except ProductManageError as exc:
            _record_batch_status_failure(
                product_id=product_id,
                target_status=target_status,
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
                "message": "商品状态修改成功。",
                "details": {},
            }
        )

    return {
        "batch_id": audit_context["batch_id"],
        "target_status": target_status,
        "requested_count": len(product_ids),
        "success_count": success_count,
        "failed_count": len(product_ids) - success_count,
        "results": results,
    }


def _record_batch_status_failure(
    *,
    product_id,
    target_status,
    operator,
    failure,
    audit_context,
):
    """为每个业务失败项写入可折叠的批次日志。"""
    product = Product.objects.filter(pk=product_id).only(
        "id",
        "sku",
        "name_zh",
    ).first()
    changes = {"attempted_status": target_status}
    if failure.details.get("missing_fields"):
        changes["missing_fields"] = failure.details["missing_fields"]
    target_name = ""
    if product:
        target_name = (
            product.sku or product.name_zh or f"商品 {product.pk}"
        )

    create_operation_log(
        operator=operator,
        module="products",
        action="products.change_status",
        action_name="修改商品状态",
        target_type="product",
        target_id=product_id,
        target_name=target_name,
        changes=changes,
        result=OperationLog.Result.FAILED,
        failure_code=failure.code,
        failure_message=failure.message,
        audit_context=audit_context,
    )
