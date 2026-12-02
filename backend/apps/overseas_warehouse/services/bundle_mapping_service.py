"""
-*- coding: utf-8 -*-
@File  : bundle_mapping_service.py
@Author: 61ackPink
@Time  : 2026/12/02
@Desc  : 保存海外仓账号下的组合商品及子件用量
"""

from django.db import transaction

from apps.overseas_warehouse.models import BundleMapping, BundleMappingItem
from apps.overseas_warehouse.services.connection_access import get_active_connection


@transaction.atomic
def save_bundle_mapping(connection_id: int, mapping: dict) -> BundleMapping:
    """
    保存一条组合及它的完整子件清单。任何一步失败时一起回滚
    Args:
        connection_id:
        mapping:

    Returns:

    """
    connection = get_active_connection(connection_id, for_update=True)

    # 同一账号里按来源 ID 找原记录，重复保存时更新这一条。
    bundle, _ = BundleMapping.objects.update_or_create(
        connection=connection,
        external_id=mapping["external_id"],
        defaults={
            "bundle_sku": mapping["bundle_sku"],
            "name": mapping["name"],
        },
    )

    # 这次传入的是该组合的完整子件清单。替换旧清单时，移除的子件也会被清掉。
    bundle.items.all().delete()
    BundleMappingItem.objects.bulk_create([
        BundleMappingItem(bundle=bundle, customer_sku=sku, required_quantity=quantity)
        for sku, quantity in mapping["required_quantities"].items()
    ])

    return bundle


def list_bundle_mappings(connection_id: int, *, page: int = 1, page_size: int = 20) -> dict:
    """
    按连接读取一页本地组合和每套所需的子件数量。

    Args:
        connection_id: 当前选中的海外仓连接 ID。
        page: 要读取的页码，从 1 开始。
        page_size: 每页最多返回多少条组合。

    Returns:
        count 为该连接下的组合总数，results 为当前页，没有记录时为空列表。
        results 中每条组合的结构如下：
        {
            "bundle_id": 本地组合记录 ID,
            "external_id": "元仓记录 ID",
            "bundle_sku": "组合 SKU",
            "name": "组合名称",
            "required_quantities": {"子件 SKU": 每套用量},
        }
    """
    if page < 1 or page_size < 1:
        raise ValueError("页码和每页条数必须大于 0。")

    connection = get_active_connection(connection_id)
    bundles = BundleMapping.objects.filter(connection=connection).order_by("bundle_sku", "id")
    count = bundles.count()
    start = (page - 1) * page_size
    # 只取当前页的子件，避免为了显示这一页把整个账号的子件都查出来。
    page_bundles = bundles.prefetch_related("items")[start:start + page_size]

    result = []
    for bundle in page_bundles:
        required_quantities = {}
        for item in bundle.items.all():
            required_quantities[item.customer_sku] = item.required_quantity

        result.append({
            "bundle_id": bundle.pk,
            "external_id": bundle.external_id,
            "bundle_sku": bundle.bundle_sku,
            "name": bundle.name,
            "required_quantities": required_quantities,
        })

    total_pages = max(1, (count + page_size - 1) // page_size)
    return {"count": count, "page": page, "page_size": page_size, "total_pages": total_pages, "results": result}
