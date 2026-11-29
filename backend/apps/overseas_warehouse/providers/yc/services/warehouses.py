"""
-*- coding: utf-8 -*-
@File  : warehouses.py
@Author: 61ackPink
@Time  : 2026/11/29
@Desc  : 检查元仓账号并整理仓库清单
"""

from apps.overseas_warehouse.providers.contracts.errors import ERPConnectionError
from apps.overseas_warehouse.providers.contracts.warehouse import WarehouseRecord

from ..api.client import invalid_response
from ..api.endpoints import request_warehouses


def check_connection(client):
    # 管理员点测试连接时重新登录，确认当前配置真的还能用。
    return len(_read_warehouse_items(client, verify_credentials=True))


def list_warehouses(client) -> tuple[WarehouseRecord, ...]:
    """给仓库同步用的清单。发现坏行时整份报错，避免后续误判为仓库消失。"""
    records = []
    seen_codes = set()
    for item in _read_warehouse_items(client):
        code = _required_code(item.get("code"))
        site_code = _required_code(item.get("siteCode"))
        name = item.get("name")
        if name is not None and not isinstance(name, str):
            raise invalid_response()
        # 同一账号下仓库编码要唯一。比较时忽略大小写，返回时保留原编码和前导零。
        key = code.casefold()
        if key in seen_codes:
            raise invalid_response()
        seen_codes.add(key)
        records.append(WarehouseRecord(warehouse_code=code, site_code=site_code, name=(name or "").strip()))
    return tuple(records)


def _read_warehouse_items(client, *, verify_credentials=False):
    response = request_warehouses(client, verify_credentials=verify_credentials)
    if response.get("state") != "000001":
        if response.get("state") in ("000401", "000403"):
            raise ERPConnectionError("erp_warehouse_access_denied", "元仓拒绝读取仓库，请检查账号权限。")
        raise ERPConnectionError("erp_warehouse_query_failed", "元仓仓库查询失败。")

    warehouses = response.get("data")
    if not isinstance(warehouses, list) or not all(isinstance(item, dict) for item in warehouses):
        raise invalid_response()
    return warehouses


def _required_code(value):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > 100 or not value.isprintable():
        raise invalid_response()
    return value.strip()
