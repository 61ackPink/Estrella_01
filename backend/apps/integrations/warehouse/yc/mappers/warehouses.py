"""
-*- coding: utf-8 -*-
@File  : warehouses.py
@Author: 61ackPink
@Time : 2026/12/7 17:21
@Desc : 
"""
from apps.integrations.warehouse.yc.api.client import YcRequestsError


def map_warehouses(rows: list[dict]) -> list[dict]:
    """
    将元仓仓库字段转换成项目统一的仓库资料
    Args:
        rows:

    Returns:

    """
    warehouses = []
    for row in rows:
        if not isinstance(row, dict):
            raise YcRequestsError("yc_invalid_response", "元仓仓库记录格式不正确。")

        # 1. 保留字符串编码和前导零，只去掉两端空白
        code = row.get("code")
        if not isinstance(code, str) or not code.strip():
            raise YcRequestsError(
                "yc_invalid_response", "元仓仓库记录缺少有效的编码。"
            )
        # 2. 将元仓字段转换为统一字段。
        warehouses.append({
            "warehouse_code": code.strip(),
            "name": _optional_text(row.get("name"), "仓库名称"),
            "site_code": _optional_text(row.get("siteCode"), "站点编码"),
        })

    return warehouses

def _optional_text(value, field_name: str) -> str | None:
    """
    清理可选文本，缺失或只有空白时返回 None
    Args:
        value:
        field_name:

    Returns:

    """
    if value is None:
        return None
    if not isinstance(value, str):
        raise YcRequestsError(
            "yc_invalid_response", f"元仓返回的{field_name}格式不正确。"
        )
    return value.strip() or None
