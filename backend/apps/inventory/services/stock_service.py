"""
-*- coding: utf-8 -*-
@File  : stock_service.py
@Author: 61ackPink
@Time : 2026/12/9 14:50
@Desc : 查询并整理新版整仓库存
"""
from django.core.exceptions import ValidationError

from apps.integrations.warehouse.query import get_stock
from apps.warehouse.models import Warehouse

from apps.integrations.warehouse.config import field_config


def get_warehouse_stock(*, connection_id: int, warehouse_id: int,) -> dict:
    """
    获取一条连接下指定仓库的全部库存
    Args:
        connection_id:
        warehouse_id:

    Returns:

    """
    # 1. 用本地仓库 ID 核对归属和启用状态。
    warehouse = Warehouse.objects.filter(
        pk=warehouse_id,
        connection_id=connection_id,
    ).first()

    if warehouse is None:
        raise ValidationError("该连接下没有这个仓库。", code="warehouse_not_available")

    if not warehouse.is_enabled:
        raise ValidationError("该仓库已停用，请选择其他仓库。", code="warehouse_inactive")

    # 2. 用仓库编码查询整仓库存。
    connection, stock = get_stock(connection_id, warehouse.warehouse_code)

    # 按系统库存字段配置组织接口返回。
    stock_fields = field_config["stock"]
    results = [
        {field_name: row[field_name] for field_name in stock_fields}
        for row in stock["results"]
    ]

    return {
        "connection_id": connection.pk,
        "warehouse": {
            "id": warehouse.pk,
            "warehouse_code": warehouse.warehouse_code,
            "name": warehouse.name,
            "site_code": warehouse.site_code,
        },
        "count": stock["count"],
        "fetched_at": stock["fetched_at"],
        "results": results,
    }