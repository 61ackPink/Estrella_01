"""
-*- coding: utf-8 -*-
@File  : warehouses.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 把元仓返回的仓库清单转换为配置页需要的数据
"""

from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.providers.yc.services.connection import validate_customer_warehouses


def build_warehouse_list(response):
    """只取仓库编码、名称和站点编码，保留元仓返回的顺序。"""
    warehouses = []
    seen_codes = set()
    for row in validate_customer_warehouses(response):
        # 仓库编码是标识，直接保留文本，避免把 055 变成 55。
        code = row["code"].strip()
        code_key = code.casefold()
        if code_key in seen_codes:
            # 后续按编码绑定仓库，同一连接下重码会让管理员无法选准仓库。
            raise ConnectionServiceError("yc_invalid_response", "元仓仓库清单存在重复编码。")
        seen_codes.add(code_key)
        warehouses.append({
            "warehouse_code": code,
            "name": _optional_text(row.get("name")),
            "site_code": _optional_text(row.get("siteCode")),
        })
    return warehouses


def _optional_text(value):
    """把未提供或只有空格的资料返回为空，类型异常时提示上游数据有误。"""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ConnectionServiceError("yc_invalid_response", "元仓仓库响应格式不正确。")
    return value.strip() or None
