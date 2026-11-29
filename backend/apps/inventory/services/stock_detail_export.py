"""
-*- coding: utf-8 -*-
@File  : stock_detail_export.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 按指定快照导出单仓库存明细
"""

from django.shortcuts import get_object_or_404
from django.utils import timezone
from openpyxl import Workbook

from apps.audit.services import create_operation_log
from apps.inventory.services.stock_export_selection import select_export_rows
from apps.inventory.services.stock_export_workbook import write_export_row, write_export_table
from apps.inventory.services.stock_query import filter_stock_records, scoped_stock_snapshots
from apps.overseas_warehouse.services.warehouse_scope import visible_stock_sources
from apps.inventory.services.stock_status import availability_status
from common.excel import serialize_workbook


EXPORT_VERSION = "inventory-stock-detail-export-v1"
MAX_EXPORT_RECORDS = 10000
QUANTITY_COLUMNS = (
    ("total", "总库存"),
    ("available", "可用库存"),
    ("waiting_for_shelf", "待上架库存"),
    ("preparing", "备货数量"),
    ("transferring", "调拨数量"),
)
EXPORT_COLUMNS = (
    ("id", "明细编号", 24),
    ("position", "行号", 12),
    ("external_sku", "ERP SKU", 28),
    ("external_site_code", "ERP 站点编码", 18),
    *((field, label, 36) for field, label in QUANTITY_COLUMNS),
    ("availability_status", "可用库存状态", 22),
)
EXPORT_COLUMNS_BY_CODE = {code: (label, width) for code, label, width in EXPORT_COLUMNS}


class StockDetailExportTooLarge(Exception):
    """明细条数超出单次导出上限。"""


def export_stock_details(*, source_id, snapshot_id, filters, operator, audit_context,
                         record_ids=None, fields=None):
    source = get_object_or_404(visible_stock_sources(), pk=source_id)
    snapshot = get_object_or_404(scoped_stock_snapshots(source), pk=snapshot_id)
    queryset = filter_stock_records(snapshot.records.all(), **filters)
    if record_ids is not None:
        queryset = queryset.filter(pk__in=record_ids)
    records = list(queryset[:MAX_EXPORT_RECORDS + 1])
    if len(records) > MAX_EXPORT_RECORDS:
        raise StockDetailExportTooLarge
    if record_ids is not None:
        records = select_export_rows({record.pk: record for record in records}, record_ids)

    content = _build_workbook(
        source, snapshot, records, filters.get("low_stock_threshold"),
        fields=fields, selected=record_ids is not None,
    )
    changes = {"snapshot_id": snapshot.pk, "exported_record_count": len(records)}
    if record_ids is not None:
        changes["selected_only"] = True
    if fields is not None:
        changes["exported_fields"] = fields
    create_operation_log(
        operator=operator, module="inventory", action="inventory_stock.export_excel",
        action_name="导出单仓库存明细 Excel", target_type="inventory_stock_source",
        target_id=source.pk, target_name=source.warehouse_code,
        changes=changes,
        audit_context=audit_context,
    )
    return content


def _build_workbook(source, snapshot, records, threshold, *, fields, selected):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "单仓库存明细"
    codes = fields if fields is not None else EXPORT_COLUMNS_BY_CODE
    write_export_table(
        sheet, [EXPORT_COLUMNS_BY_CODE[code] for code in codes],
        (_record_values(record, threshold, codes) for record in records),
    )

    info = workbook.create_sheet("快照信息")
    info.column_dimensions["A"].width = 24
    info.column_dimensions["B"].width = 76
    rows = [
        ("导出版本", EXPORT_VERSION),
        ("仓库来源编号", str(source.pk)),
        ("ERP 仓库编码", source.warehouse_code),
        ("快照编号", str(snapshot.pk)),
        ("快照读取时间", timezone.localtime(snapshot.fetched_at).isoformat()),
        ("最近回退时间", timezone.localtime(snapshot.last_fallback_at).isoformat() if snapshot.last_fallback_at else None),
        ("最近回退原因", snapshot.last_fallback_code or None),
        ("导出条数", len(records)),
        ("低库存阈值", _quantity_text(threshold)),
        ("库存数量", "按文本保存原始精度。空白表示数量未知，零值保留。"),
    ]
    if selected:
        rows.append(("导出范围", "选中记录"))
    if fields is not None:
        rows.append(("导出字段", "、".join(fields)))
    for row_number, values in enumerate(rows, start=1):
        write_export_row(info, row_number, values)
    return serialize_workbook(workbook)


def _record_values(record, threshold, codes):
    values = {
        "id": str(record.pk),
        "position": record.position,
        "external_sku": record.external_sku,
        "external_site_code": record.external_site_code,
        "availability_status": availability_status(record.available, threshold),
        **{field: _quantity_text(getattr(record, field)) for field, _ in QUANTITY_COLUMNS},
    }
    return [values[code] for code in codes]


def _quantity_text(value):
    return None if value is None else format(value, "f")
