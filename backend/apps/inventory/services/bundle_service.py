"""
-*- coding: utf-8 -*-
@File  : bundle_service.py
@Author: 61ackPink
@Time : 2026/12/12 17:34
@Desc : 比较并保存第三方连接下的组合和子商品，记录同步结果
"""
from datetime import date, datetime, time, timedelta

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.audit.services import create_operation_log
from apps.integrations.models import IntegrationConnection
from apps.inventory.models import BundleMapping, BundleMappingItem

BUNDLE_BATCH_SIZE = 500

BUNDLE_ITEM_FIELDS = (
    "product_sku",
    "erp_sku",
    "product_name",
    "required_quantity",
    "img_url",
    "status",
)


def _parse_source_time(value: str | None, ) -> datetime | None:
    """
    将来源时间转成带时区的时间，来源为空时返回 None。
    Args:
        value:

    Returns:

    """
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


def _prepare_bundle(row: dict, existing_bundles: dict[str, BundleMapping], ) -> tuple[str, dict, list[dict] | None]:
    """
    比较一条采集记录与已预取的本地组合，整理待写入的数据。

    Args:
        row: 转换后的组合和完整子商品清单。
        existing_bundles: 按服务商组合 ID 索引的本地组合。

    Returns:
        来源 ID、需要写入的主表字段和需要替换的子商品清单。
        子商品为 None 表示无需更新，空列表表示清空已有子商品。
    """

    # 1. 采集结果的 bundle_id 是服务商 ID，入库时对应 external_id。
    external_id = row.get("bundle_id")
    bundle_sku = row.get("bundle_sku")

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

    # 2. 再次采集到的组合恢复有效，旧版本只能恢复状态，不能覆盖本地资料。
    restore = bundle is not None and not bundle.is_active
    if (
            bundle is not None
            and source_updated_at is not None
            and bundle.source_updated_at is not None
            and source_updated_at < bundle.source_updated_at
    ):
        return external_id, {"is_active": True} if restore else {}, None

    # 3. 新组合保留全部字段，已有组合只保留发生变化的字段。
    if bundle is not None:
        values = {
            field: value for field, value in values.items()
            if getattr(bundle, field) != value
        }
        if restore:
            values["is_active"] = True

    # 4. 按 SKU 比较完整子件清单，接口返回顺序变化也能正确比较。
    incoming_items = {
        item["product_sku"]: {field: item.get(field) for field in BUNDLE_ITEM_FIELDS}
        for item in row["items"]
    }
    # 使用提前预取的子商品，按 SKU 建立字典。
    saved_items = {}

    if bundle is not None:
        saved_items = {
            item.product_sku: {
                field: getattr(item, field)
                for field in BUNDLE_ITEM_FIELDS
            }
            for item in bundle.items.all()
        }

    items = list(incoming_items.values()) if incoming_items != saved_items else None
    return external_id, values, items


def _create_bundles(connection: IntegrationConnection, new_bundles: dict[str, tuple[dict, list[dict]]], ) -> int:
    """
    批量写入新组合和子商品。

    Args:
        connection: 已锁定的第三方连接。
        new_bundles: 按来源 ID 保存的主表字段和子商品清单。

    Returns:
        成功新增的组合数量。
    """

    # 1. 按批次创建组合，限制每次写入和回查的记录数。
    external_ids = list(new_bundles)
    for start in range(0, len(external_ids), BUNDLE_BATCH_SIZE):
        batch = external_ids[start:start + BUNDLE_BATCH_SIZE]
        parents = []
        for external_id in batch:
            values, _ = new_bundles[external_id]
            parents.append(BundleMapping(connection=connection, external_id=external_id, **values))
        BundleMapping.objects.bulk_create(parents)

        # 2. MySQL 批量新增后按连接和来源 ID 回查主键，避免依赖自增顺序。
        bundle_ids = dict(
            BundleMapping.objects.filter(connection=connection, external_id__in=batch)
            .values_list("external_id", "pk")
        )
        if bundle_ids.keys() != set(batch):
            raise ValidationError("未能匹配全部新增组合，请重新同步。")

        # 3. 将每个子商品关联到对应的本地组合。
        children = []
        for external_id in batch:
            _, items = new_bundles[external_id]
            children.extend(
                BundleMappingItem(bundle_id=bundle_ids[external_id], **item)
                for item in items
            )
        BundleMappingItem.objects.bulk_create(children, batch_size=BUNDLE_BATCH_SIZE)

    return len(external_ids)


def _update_bundles(changes: list[tuple[BundleMapping, dict, list[dict] | None]], ) -> None:
    """
    按变化字段分组更新主表，分批替换有变化的子商品清单。
    Args:
        changes:

    Returns:

    """

    # 1. 每组只写入实际发生变化的字段，避免覆盖来源未提供的时间。
    groups = {}
    replacements = []
    for bundle, values, items in changes:
        if items is not None:
            replacements.append((bundle.pk, items))
        if not values:
            continue
        for field, value in values.items():
            setattr(bundle, field, value)
        groups.setdefault(tuple(values), []).append(bundle)

    # 2. 限制每次生成的 UPDATE 语句大小。
    for fields, bundles in groups.items():
        for start in range(0, len(bundles), BUNDLE_BATCH_SIZE):
            batch = bundles[start:start + BUNDLE_BATCH_SIZE]
            BundleMapping.objects.bulk_update(batch, fields)

    # 3. 空清单也要删除旧子商品，未变化的清单保留原记录。
    for start in range(0, len(replacements), BUNDLE_BATCH_SIZE):
        batch = replacements[start:start + BUNDLE_BATCH_SIZE]
        bundle_ids = [bundle_id for bundle_id, _ in batch]
        BundleMappingItem.objects.filter(bundle_id__in=bundle_ids).delete()
        children = [
            BundleMappingItem(bundle_id=bundle_id, **item)
            for bundle_id, items in batch
            for item in items
        ]
        BundleMappingItem.objects.bulk_create(children, batch_size=BUNDLE_BATCH_SIZE)


def _save_conflicting_bundles(connection, bundles, existing_bundles, new_bundles, seen_ids, changes):
    """
    批量新增遇到唯一键冲突时，按数据库的匹配结果重新核对组合。
    Args:
        connection:
        bundles:
        existing_bundles:
        new_bundles:
        seen_ids:
        changes:

    Returns:

    """
    # MySQL 可能将大小写不同的来源 ID 视为同一条记录。
    # 只在唯一键冲突时逐条匹配，用本地主键检查重复。
    saved_ids = {existing_bundles[key].pk for key in seen_ids if key in existing_bundles}
    created_count = 0
    for row in bundles:
        external_id = row["bundle_id"].strip()
        if external_id not in new_bundles:
            continue
        values, items = new_bundles[external_id]
        bundle, created = BundleMapping.objects.get_or_create(
            connection=connection, external_id=external_id, defaults=values,
        )
        if bundle.pk in saved_ids:
            raise ValidationError("本次采集包含重复的组合来源 ID。") from None
        saved_ids.add(bundle.pk)
        if created:
            BundleMappingItem.objects.bulk_create([
                BundleMappingItem(bundle=bundle, **item) for item in items
            ], batch_size=BUNDLE_BATCH_SIZE)
            created_count += 1
        else:
            _, values, items = _prepare_bundle(row, {external_id: bundle})
            if values or items is not None:
                changes.append((bundle, values, items))
    return created_count


def _sync_bundle_status(connection_id: int, seen_ids: set[str], complete_range: tuple[date, date] | None) -> int:
    """记录本次采集时间，仅在完整日期范围内标记缺失组合，返回失效数量。"""
    local = BundleMapping.objects.filter(connection_id=connection_id)
    synced_at = timezone.now()
    external_ids = list(seen_ids)
    for start in range(0, len(external_ids), BUNDLE_BATCH_SIZE):
        batch = external_ids[start:start + BUNDLE_BATCH_SIZE]
        local.filter(external_id__in=batch).update(last_synced_at=synced_at)

    # 单独保存部分记录时，无法根据缺失判断其他组合是否有效。
    if complete_range is None:
        return 0

    # 使用来源创建时间和本地时区，包含结束日全天，跳过创建时间未知的组合。
    start_date, end_date = complete_range
    tz = timezone.get_default_timezone()
    start_at = timezone.make_aware(datetime.combine(start_date, time.min), tz)
    end_at = timezone.make_aware(datetime.combine(end_date + timedelta(days=1), time.min), tz)
    return local.filter(
        is_active=True,
        source_created_at__gte=start_at,
        source_created_at__lt=end_at,
    ).exclude(external_id__in=external_ids).update(is_active=False)


@transaction.atomic
def save_bundles(
        connection_id: int, bundles: list[dict], *, complete_range: tuple[date, date] | None = None,
        sync_mode: str = "full", operator=None, audit_context=None,
) -> dict[str, int]:
    """
    保存一条连接采集到的整批组合关系

    Args:
        connection_id: 第三方连接 ID。
        bundles: 采集结果中已经转换好的 results 列表。
        complete_range: 已完整采集的创建日期范围，包含起止日。部分保存时留空。
        sync_mode: 同步方式，full 全量同步，incremental 增量同步。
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

    # 3. 收集新增和变化的组合，每条组合最多计入一次更新。
    created_count = 0
    seen_ids = set()
    new_bundles = {}
    changes = []

    for row in bundles:
        external_id, values, items = _prepare_bundle(row, existing_bundles)
        if external_id in seen_ids:
            raise ValidationError("本次采集包含重复的组合来源 ID。")
        seen_ids.add(external_id)

        bundle = existing_bundles.get(external_id)
        if bundle is None:
            new_bundles[external_id] = (values, items or [])
        elif values or items is not None:
            changes.append((bundle, values, items))

    # 4. 批量新增组合。数据库唯一键冲突时回滚本次新增，再核对来源 ID。
    if new_bundles:
        try:
            with transaction.atomic():
                created_count = _create_bundles(connection, new_bundles)
        except IntegrityError as exc:
            if not exc.args or exc.args[0] != 1062:
                raise

            created_count = _save_conflicting_bundles(
                connection, bundles, existing_bundles, new_bundles, seen_ids, changes,
            )

    # 5. 统一更新已有组合，只有子商品变化时也算一次更新。
    _update_bundles(changes)
    inactive_count = _sync_bundle_status(connection_id, seen_ids, complete_range)
    counts = {
        "created_count": created_count,
        "updated_count": len(changes),
        "unchanged_count": len(bundles) - created_count - len(changes),
    }

    # 6. 整理本次同步的操作日志数据。
    log_changes = counts.copy()

    # 完整采集指定日期范围时，记录同步方式、日期范围和失效数量。
    if complete_range is not None:
        start_date, end_date = complete_range

        log_changes.update({
            "sync_mode": sync_mode,
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "deactivated_count": inactive_count,
        })

    # 7. 写入操作日志，确保组合入库和日志记录在同一事务中完成。
    create_operation_log(
        operator=operator,
        module="inventory",
        action="inventory.sync_bundles",
        action_name="同步组合关系",
        target_type="integration_connection",
        target_id=connection.pk,
        target_name=connection.name,
        changes=log_changes,
        audit_context=audit_context,
    )

    return counts
