"""
-*- coding: utf-8 -*-
@File  : stock_status.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 按已知可用量判断库存状态
"""

from decimal import Decimal


def availability_status(available, threshold=None):
    if available is None:
        return "unknown"
    if available < 0:
        return "negative"
    if available == 0:
        return "out_of_stock"
    if threshold is not None and available < threshold:
        return "low_stock"
    return "available"


def summary_availability_status(row, threshold=None):
    # 少了仓库或映射时，小计即使为零也不能判断整组商品无库存。
    if (
        row["unconfigured_mapping_count"]
        or row["metric_source_counts"]["available"] != row["expected_source_count"]
        or row["totals"]["available"] is None
    ):
        return "unknown"
    return availability_status(Decimal(row["totals"]["available"]), threshold)
