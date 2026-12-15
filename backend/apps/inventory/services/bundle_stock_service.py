"""
-*- coding: utf-8 -*-
@File  : bundle_stock_service.py
@Author: 61ackPink
@Time : 2026/12/12 18:30
@Desc : 根据组合关系和仓库实时库存计算可组套数
"""

from apps.inventory.models import BundleMapping
from apps.inventory.services.stock_service import get_warehouse_stock


def get_warehouse_bundle_stock(*, connection_id: int, warehouse_id: int, ) -> dict:
    """
    查询指定仓库的组合库存。

    Args:
        connection_id: 第三方连接 ID，用于筛选本地组合关系。
        warehouse_id: 系统本地仓库 ID，用于查询实时库存。

    Returns:
        包含连接 ID、仓库信息、库存获取时间、组合总数和组合明细的字典。
    """

    # 1. 复用现有服务校验仓库归属和启停状态，查询一次整仓库存。
    stock = get_warehouse_stock(
        connection_id=connection_id,
        warehouse_id=warehouse_id,
        include_mappings=False,
    )

    # 2. 按商品 SKU 汇总可用库存，方便后面按子件 SKU 查找。
    #    同一 SKU 出现多条明细时累加，空数量按 0 处理。
    available_by_sku = {}
    for row in stock["results"]:
        product_sku = row["product_sku"]
        available_quantity = row["available_quantity"] or 0
        available_by_sku[product_sku] = (
            available_by_sku.get(product_sku, 0) + available_quantity
        )

    # 3. 读取当前连接下的组合，并一次预取所有关联子件。
    bundles = (
        BundleMapping.objects.filter(connection_id=connection_id, is_active=True)
        .prefetch_related("items")
        .order_by("bundle_sku", "id")
    )

    # 4. 整理每个组合的子商品，再按子商品库存计算可组套数。
    results = []
    for bundle in bundles:
        items = []
        for item in bundle.items.all():
            available_quantity = max(0, available_by_sku.get(item.product_sku, 0))
            items.append({
                "product_sku": item.product_sku,
                "erp_sku": item.erp_sku,
                "product_name": item.product_name,
                "required_quantity": item.required_quantity,
                "available_quantity": available_quantity,
                "img_url": item.img_url,
                "status": item.status,
            })

        # 每个子商品能凑出的套数取最小值，空组合按 0 套处理。
        available_sets = min(
            (item["available_quantity"] // item["required_quantity"] for item in items),
            default=0,
        )

        results.append({
            "id": bundle.pk,
            "bundle_sku": bundle.bundle_sku,
            "bundle_name": bundle.bundle_name,
            "img_url": bundle.img_url,
            "available_sets": available_sets,
            "items": items,
        })

    # 5. 返回仓库信息和所有组合的可组套数。
    return {
        "connection_id": stock["connection_id"],
        "warehouse": stock["warehouse"],
        "fetched_at": stock["fetched_at"],
        "count": len(results),
        "results": results,
    }
