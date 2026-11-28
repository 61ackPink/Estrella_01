"""
-*- coding: utf-8 -*-
@File  : stock_export_selection.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 核对所选导出行是否都在允许范围内
"""


class StockExportSelectionUnavailable(Exception):
    """所选记录中至少一条超出当前导出范围。"""


def select_export_rows(rows_by_id, selected_ids):
    # 不能只导出能找到的行，调用方会误以为所有勾选记录都已导出。
    try:
        return [rows_by_id[record_id] for record_id in selected_ids]
    except KeyError:
        raise StockExportSelectionUnavailable from None
