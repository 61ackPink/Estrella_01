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
from apps.inventory.services.stock_export_workbook import write_export_row, write_export_table
from apps.inventory.services.stock_query import filter_stock_records, scoped_stock_snapshots, visible_stock_sources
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
    ("明细编号", 24),
    ("行号", 12),
    ("ERP SKU", 28),
    ("ERP 站点编码", 18),
    *((label, 36) for _, label in QUANTITY_COLUMNS),
    ("可用库存状态", 22),
)


class StockDetailExportTooLarge(Exception):
    """明细条数超出单次导出上限。"""


def export_stock_details(*, source_id, snapshot_id, filters, operator, audit_context):
    source = get_object_or_404(visible_stock_sources(), pk=source_id)
    snapshot = get_object_or_404(scoped_stock_snapshots(source), pk=snapshot_id)
    queryset = filter_stock_records(snapshot.records.all(), **filters)
    records = list(queryset[:MAX_EXPORT_RECORDS + 1])
    if len(records) > MAX_EXPORT_RECORDS:
        raise StockDetailExportTooLarge

    content = _build_workbook(source, snapshot, records, filters.get("low_stock_threshold"))
    create_operation_log(
        operator=operator, module="inventory", action="inventory_stock.export_excel",
        action_name="导出单仓库存明细 Excel", target_type="inventory_stock_source",
        target_id=source.pk, target_name=source.warehouse_code,
        changes={"snapshot_id": snapshot.pk, "exported_record_count": len(records)},
        audit_context=audit_context,
    )
    return content


def _build_workbook(source, snapshot, records, threshold):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "单仓库存明细"
    write_export_table(sheet, EXPORT_COLUMNS, (_record_values(record, threshold) for record in records))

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
    for row_number, values in enumerate(rows, start=1):
        write_export_row(info, row_number, values)
    return serialize_workbook(workbook)


def _record_values(record, threshold):
    return [
        str(record.pk), record.position, record.external_sku, record.external_site_code,
        *(_quantity_text(getattr(record, field)) for field, _ in QUANTITY_COLUMNS),
        availability_status(record.available, threshold),
    ]


def _quantity_text(value):
    return None if value is None else format(value, "f")
