"""
-*- coding: utf-8 -*-
@File  : bundle_service.py
@Author: 61ackPink
@Time : 2026/12/12 17:34
@Desc : 
"""
from datetime import datetime

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.audit.services import create_operation_log
from apps.integrations.models import IntegrationConnection
from apps.inventory.models import BundleMapping, BundleMappingItem

BUNDLE_ITEM_FIELDS = (
    "product_sku",
    "erp_sku",
    "product_name",
    "required_quantity",
    "img_url",
    "status",
)


def _parse_source_time(value: str | None, ) -> datetime | None:
    """将来源时间转成带时区的时间，来源为空时返回 None。"""
    if not value:
        return None

    try:
        parsed = parse_datetime(value)
    except (TypeError, ValueError):
        parsed = None

    if parsed is None:
        raise ValidationError("组合来源时间格式不正确。")

    if timezone.is_naive(parsed):
        return timezone.make_aware(parsed, timezone.get_default_timezone())

    return parsed


def _get_existing_bundles(connection_id: int, ) -> dict[str, BundleMapping]:
    """
    批量读取指定连接下已有的组合及其子商品。

    Args:
        connection_id: 第三方连接 ID。

    Returns:
        以服务商组合 ID 为键，组合模型对象为值的字典。
    """

    # 1. 查询当前连接下的全部组合，并批量预取子商品。
    bundles = (
        BundleMapping.objects.filter(connection_id=connection_id)
        .prefetch_related("items")
    )

    # 2. 以服务商组合 ID 建立索引，方便后续快速查找。
    return {
        bundle.external_id: bundle
        for bundle in bundles
    }


def _save_bundle(connection: IntegrationConnection, row: dict, seen_ids: set[int], existing_bundles: dict[str, BundleMapping],) -> str:
    """
    保存一条组合和完整的子件清单，返回本次保存结果
    Args:
        connection:
        row:
        seen_ids:

    Returns:

    """

    # 1. 采集结果的 bundle_id 是服务商 ID，入库时对应 external_id。
    external_id = row["bundle_id"]
    bundle_sku = row["bundle_sku"]

    if not isinstance(external_id, str) or not external_id.strip():
        raise ValidationError("组合缺少有效的来源 ID。")
    if not isinstance(bundle_sku, str) or not bundle_sku.strip():
        raise ValidationError("组合缺少有效的 SKU。")

    source_updated_at = _parse_source_time(row.get("update_at"))
    values = {
        "bundle_sku": bundle_sku.strip(),
        "bundle_name": row.get("bundle_name"),
        "img_url": row.get("img_url"),
        "creator": row.get("creator"),
        "status": row.get("status"),
    }

    # 来源未提供时间时，保留本地已有时间。
    source_created_at = _parse_source_time(row.get("create_at"))
    if source_created_at is not None:
        values["source_created_at"] = source_created_at
    if source_updated_at is not None:
        values["source_updated_at"] = source_updated_at

    # 从提前查询好的组合字典中查找当前组合。
    external_id = external_id.strip()
    bundle = existing_bundles.get(external_id)
    created = False

    # 本地不存在时，创建组合并加入字典。
    if bundle is None:
        bundle, created = BundleMapping.objects.get_or_create(
            connection=connection,
            external_id=external_id,
            defaults=values,
        )
        existing_bundles[external_id] = bundle

    if bundle.pk in seen_ids:
        raise ValidationError("本次采集包含重复的组合来源 ID。")
    seen_ids.add(bundle.pk)

    # 2. 元仓明确返回更早的版本时，保留数据库中的版本。
    if (
            source_updated_at is not None
            and bundle.source_updated_at is not None
            and source_updated_at < bundle.source_updated_at
    ):
        return "unchanged"

    # 3. 只更新发生变化的主表字段。
    changed_fields = []
    if not created:
        for field_name, value in values.items():
            if getattr(bundle, field_name) != value:
                setattr(bundle, field_name, value)
                changed_fields.append(field_name)

        if changed_fields:
            bundle.save(update_fields=changed_fields)

    # 4. 按 SKU 比较完整子件清单，接口返回顺序变化也能正确比较。
    incoming_items = {
        item["product_sku"]: {field: item.get(field) for field in BUNDLE_ITEM_FIELDS}
        for item in row["items"]
    }
    # 使用提前预取的子商品，按 SKU 建立字典。
    saved_items = {}

    if not created:
        saved_items = {
            item.product_sku: {
                field: getattr(item, field)
                for field in BUNDLE_ITEM_FIELDS
            }
            for item in bundle.items.all()
        }

    items_changed = incoming_items != saved_items
    if items_changed:
        bundle.items.all().delete()
        BundleMappingItem.objects.bulk_create([
            BundleMappingItem(bundle=bundle, **item)
            for item in incoming_items.values()
        ])

    if created:
        return "created"

    return "updated" if changed_fields or items_changed else "unchanged"


@transaction.atomic
def save_bundles(connection_id: int, bundles: list[dict], *, operator=None, audit_context=None, ) -> dict[str, int]:
    """
    保存一条连接采集到的整批组合关系

    Args:
        connection_id: 第三方连接 ID。
        bundles: 采集结果中已经转换好的 results 列表。
        operator: 发起同步的操作人。
        audit_context: 操作日志需要的请求上下文。

    Returns:
        新增、更新和未变化的组合条数。
    """

    # 1. 锁定连接，让同一个连接的两次入库按顺序执行。
    connection = IntegrationConnection.objects.select_for_update().get(pk=connection_id)
    if not connection.is_active:
        raise ValidationError({"connection_id": "该第三方连接已停用。"})

    # 2. 批量读取当前连接下已有的组合及子商品。
    existing_bundles = _get_existing_bundles(connection.pk) if bundles else {}

    # 3. 逐条比较并保存组合数据。
    counts = {"created_count": 0, "updated_count": 0, "unchanged_count": 0}
    seen_ids = set()

    for row in bundles:
        outcome = _save_bundle(
            connection=connection,
            row=row,
            seen_ids=seen_ids,
            existing_bundles=existing_bundles,
        )
        counts[f"{outcome}_count"] += 1


    # 4. 入库和操作日志在同一事务提交，只记录本批同步数量。
    create_operation_log(
        operator=operator,
        module="inventory",
        action="inventory.sync_bundles",
        action_name="同步组合关系",
        target_type="integration_connection",
        target_id=connection.pk,
        target_name=connection.name,
        changes=counts,
        audit_context=audit_context,
    )
    return counts
