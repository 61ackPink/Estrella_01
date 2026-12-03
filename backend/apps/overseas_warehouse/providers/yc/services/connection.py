"""
-*- coding: utf-8 -*-
@File  : connection.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 校验客户仓库响应
"""

from apps.overseas_warehouse.exceptions import ConnectionServiceError


def validate_customer_warehouses(response):
    """检查并取出仓库列表。没有开启仓库的账号也可能返回合法空列表。"""
    warehouses = response.get("data")
    if not isinstance(warehouses, list) or any(
        not isinstance(row, dict)
        or not isinstance(row.get("code"), str)
        or not row["code"].strip()
        for row in warehouses
    ):
        raise ConnectionServiceError("yc_invalid_response", "元仓仓库响应格式不正确。")
    return warehouses
