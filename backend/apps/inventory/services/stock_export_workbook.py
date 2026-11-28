"""
-*- coding: utf-8 -*-
@File  : stock_export_workbook.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 写入库存导出表格并保留原始文本
"""

from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter


def write_export_row(sheet, row_number, values):
    if all(value is None for value in values):
        # 只选了值全为空的列时，也要让 Excel 保留这一条明细的空白行。
        sheet.cell(row=row_number, column=1).number_format = "@"
    for column_number, value in enumerate(values, start=1):
        if value is None:
            continue
        cell = sheet.cell(row=row_number, column=column_number)
        if isinstance(value, str):
            # SKU、长数字和等号开头的商品名按文本保存，避免被 Excel 转换。
            cell.value = ILLEGAL_CHARACTERS_RE.sub("", value)
            cell.data_type = "s"
        else:
            cell.value = value


def write_export_table(sheet, columns, rows):
    sheet.append([label for label, _ in columns])
    sheet.freeze_panes = "A2"
    for index, (_, width) in enumerate(columns, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width
        sheet.cell(row=1, column=index).font = Font(bold=True)

    for row_number, values in enumerate(rows, start=2):
        write_export_row(sheet, row_number, values)
    sheet.auto_filter.ref = sheet.dimensions
