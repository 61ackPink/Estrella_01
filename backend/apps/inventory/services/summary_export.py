"""
-*- coding: utf-8 -*-
@File  : summary_export.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 把固定的跨仓库存汇总写入 Excel
"""

from openpyxl import Workbook

from apps.audit.services import create_operation_log
from apps.inventory.services.stock_export_selection import select_export_rows
from apps.inventory.services.stock_export_workbook import write_export_table
from apps.inventory.services.stock_status import summary_availability_status
from apps.inventory.services.summary_dataset import get_summary_dataset
from common.excel import serialize_workbook


EXPORT_VERSION = "inventory-summary-export-v2"

# 每列从数据集原样取值，带点号的字段从该行的子字典取值。
EXPORT_COLUMNS = (
    ("product_id", "商品编号", 24),
    ("product_sku", "内部 SKU", 24),
    ("product_name", "商品名称", 32),
    ("product_status", "商品状态", 16),
    ("data_status", "覆盖状态", 16),
    ("totals.total", "总库存", 36),
    ("totals.available", "可用库存", 36),
    ("totals.waiting_for_shelf", "待上架库存", 36),
    ("metric_source_counts.total", "总库存覆盖仓数", 20),
    ("metric_source_counts.available", "可用库存覆盖仓数", 20),
    ("metric_source_counts.waiting_for_shelf", "待上架覆盖仓数", 20),
    ("expected_source_count", "预期仓数", 16),
    ("matched_source_count", "匹配仓数", 16),
    ("ambiguous_source_count", "口径待核对仓数", 20),
    ("unconfigured_mapping_count", "无配置映射数", 20),
    ("oldest_fetched_at", "最早数据读取时间", 38),
    ("newest_fetched_at", "最新数据读取时间", 38),
    ("availability_status", "可用库存状态", 22),
    ("fallback_source_count", "回退快照仓数", 20),
)
EXPORT_COLUMNS_BY_CODE = {code: (label, width) for code, label, width in EXPORT_COLUMNS}


def export_summary_dataset(*, owner, dataset_id, audit_context, product_ids=None, fields=None):
    """跟翻页使用同一份数据。文件生成成功后先记日志，再交给调用方。"""
    dataset = get_summary_dataset(owner=owner, dataset_id=dataset_id)
    rows = dataset.rows
    if product_ids is not None:
        rows = select_export_rows({row["product_id"]: row for row in rows}, product_ids)
    content = _build_workbook(dataset, rows, fields=fields, selected=product_ids is not None)
    changes = {"exported_count": len(rows)}
    if product_ids is not None:
        changes["selected_only"] = True
    if fields is not None:
        changes["exported_fields"] = fields
    create_operation_log(
        operator=owner,
        module="inventory",
        action="inventory.export_excel",
        action_name="导出跨仓库存 Excel",
        target_type="inventory_summary_dataset",
        target_id=dataset.pk,
        changes=changes,
        audit_context=audit_context,
    )
    return content


def _build_workbook(dataset, rows, *, fields, selected):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "跨仓库存汇总"
    codes = fields if fields is not None else EXPORT_COLUMNS_BY_CODE
    write_export_table(sheet, [EXPORT_COLUMNS_BY_CODE[code] for code in codes], _export_rows(rows, codes))

    info = workbook.create_sheet("数据集信息")
    info.column_dimensions["A"].width = 22
    info.column_dimensions["B"].width = 76
    info.append(["导出版本", EXPORT_VERSION])
    info.append(["数据集编号", str(dataset.pk)])
    info.append(["商品数量", len(rows)])
    info.append(["库存数量", "按文本保留原始精度，空白表示数量未知。"])
    info.append(["覆盖状态", "complete：完整，partial：部分，no_data：无数据。"])
    info.append(["读取时间", "记录仓库数据读取时间，含时区。"])
    info.append(["回退快照仓数", "汇总中最近曾因刷新失败而回退的仓库数。空白表示生成时未记录。"])
    if selected:
        info.append(["导出范围", "选中商品"])
    if fields is not None:
        info.append(["导出字段", "、".join(fields)])
    return serialize_workbook(workbook)


def _export_rows(rows, codes):
    for row in rows:
        if "availability_status" not in row:
            row = {**row, "availability_status": summary_availability_status(row)}
        values = []
        for field in codes:
            parent, _, child = field.partition(".")
            value = row[parent][child] if child else row.get(parent)
            values.append(str(value) if field == "product_id" else value)
        yield values
