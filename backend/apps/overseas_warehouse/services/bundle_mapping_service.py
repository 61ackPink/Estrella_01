"""
-*- coding: utf-8 -*-
@File  : bundle_mapping_service.py
@Author: 61ackPink
@Time  : 2026/12/02
@Desc  : 保存海外仓账号下的组合商品及子件用量
"""

from datetime import datetime

from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.overseas_warehouse.exceptions import ConnectionServiceError

from apps.overseas_warehouse.models import BundleMapping, BundleMappingItem
from apps.overseas_warehouse.services.connection_access import get_active_connection


@transaction.atomic
def save_bundle_mapping(connection_id: int, mapping: dict) -> BundleMapping:
    """
    保存一条组合及它的完整子件清单，失败时一起回滚。

    Args:
        connection_id: 组合所属的启用连接 ID。
        mapping: 转换后的组合关系。

    Returns:
        已保存的组合主记录。
    """
    connection = get_active_connection(connection_id, for_update=True)
    bundle, _ = _save_bundle_mapping(connection, mapping)
    return bundle


@transaction.atomic
def save_bundle_mappings(connection_id: int, mappings: list[dict]) -> dict:
    """
    保存整批组合。任一条写入失败时，整批回滚。

    Args:
        connection_id: 这批组合所属的启用连接 ID。
        mappings: 已经读完、转换好的组合记录。

    Returns:
        新增、更新和保留原样的数量。
    """
    connection = get_active_connection(connection_id, for_update=True)
    counts = {"created_count": 0, "updated_count": 0, "unchanged_count": 0}
    for mapping in mappings:
        _, outcome = _save_bundle_mapping(connection, mapping)
        counts[f"{outcome}_count"] += 1
    return counts


def _save_bundle_mapping(connection, mapping: dict) -> tuple[BundleMapping, str]:
    """
    按来源记录 ID 保存组合、子件用量和图片。

    Args:
        connection: 已经加锁的海外仓连接。
        mapping: 一条转换后的组合关系。

    Returns:
        组合主记录和本次新增、更新或保留原样的结果。
    """
    values = {"bundle_sku": mapping["bundle_sku"], "name": mapping["name"]}
    # 来源缺少图片字段时保留旧图，明确返回空值时才清掉图片。
    if "image_url" in mapping:
        values["image_url"] = mapping["image_url"]
    for field in ("source_created_at", "source_updated_at"):
        value = _parse_source_time(mapping.get(field))
        if value is not None:
            values[field] = value

    # 同一账号里按来源 ID 找原记录，重复同步不会新建一条组合。
    bundle, created = BundleMapping.objects.get_or_create(
        connection=connection, external_id=mapping["external_id"], defaults=values,
    )
    required_quantities = mapping["required_quantities"]
    item_image_urls = mapping.get("item_image_urls", {})
    saved_items = {}
    if not created:
        source_updated_at = values.get("source_updated_at")
        # 元仓明确标记更早的结果时，保留已保存的新版本。
        if source_updated_at and bundle.source_updated_at and source_updated_at < bundle.source_updated_at:
            return bundle, "unchanged"

        changed_fields = []
        for field, value in values.items():
            if getattr(bundle, field) != value:
                setattr(bundle, field, value)
                changed_fields.append(field)
        if changed_fields:
            bundle.save(update_fields=changed_fields)

        saved_items = {
            sku: (quantity, image_url)
            for sku, quantity, image_url in bundle.items.values_list("customer_sku", "required_quantity", "image_url")
        }

    items = {}
    for sku, quantity in required_quantities.items():
        # 同一个子件只改了用量时，也要带上原先保存的图片。
        _, saved_image_url = saved_items.get(sku, (None, None))
        items[sku] = (quantity, item_image_urls.get(sku, saved_image_url))

    if not created:
        if saved_items == items:
            return bundle, "updated" if changed_fields else "unchanged"

        # 新清单包含该组合的全部子件，被移除的子件也要从本地清掉。
        bundle.items.all().delete()

    BundleMappingItem.objects.bulk_create([
        BundleMappingItem(bundle=bundle, customer_sku=sku, required_quantity=quantity, image_url=image_url)
        for sku, (quantity, image_url) in items.items()
    ])
    return bundle, "created" if created else "updated"


def _parse_source_time(value) -> datetime | None:
    """
    将元仓的来源时间转成数据库可以保存的时间。

    Args:
        value: 采集结果中的元仓创建时间或更新时间。

    Returns:
        带时区的时间。元仓未提供时返回 None。
    """
    if value is None or value == "":
        return None
    try:
        parsed = parse_datetime(value) if isinstance(value, str) else value
    except ValueError:
        parsed = None
    if not isinstance(parsed, datetime):
        raise ConnectionServiceError("bundle_source_time_invalid", "元仓组合的来源时间格式无效。")
    if timezone.is_naive(parsed):
        # 元仓网页的无时区时间按项目配置的上海时间读取。
        return timezone.make_aware(parsed, timezone.get_default_timezone())
    return parsed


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
            "image_url": 组合图片地址，缺图时为 None,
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
            **_bundle_fields(bundle),
            "required_quantities": required_quantities,
        })

    total_pages = max(1, (count + page_size - 1) // page_size)
    return {"count": count, "page": page, "page_size": page_size, "total_pages": total_pages, "results": result}


def read_bundle_mapping(connection_id: int, bundle_id: int) -> dict:
    """按所选连接读取一条本地组合和子件，带上同步时保存的图片。"""
    # 组合 ID 也要和连接一起查，防止拿另一个账号的组合去算当前仓的库存。
    bundle = BundleMapping.objects.filter(connection_id=connection_id, pk=bundle_id).first()
    if bundle is None:
        raise ConnectionServiceError("bundle_not_found", "当前连接下找不到该组合商品。")

    return {
        **_bundle_fields(bundle),
        "items": [
            {
                "customer_sku": item.customer_sku,
                "required_quantity": item.required_quantity,
                "image_url": item.image_url,
            }
            for item in bundle.items.order_by("customer_sku")
        ],
    }


def _bundle_fields(bundle: BundleMapping) -> dict:
    """列表和详情共用组合基本资料，字段改动集中在这里。"""
    return {
        "bundle_id": bundle.pk,
        "external_id": bundle.external_id,
        "bundle_sku": bundle.bundle_sku,
        "name": bundle.name,
        "image_url": bundle.image_url,
    }
