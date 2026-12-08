"""
-*- coding: utf-8 -*-
@File  : query.py
@Author: 61ackPink
@Time : 2026/12/7 20:07
@Desc : 按连接查询第三方仓库清单
"""

from django.core.exceptions import ValidationError

from apps.integrations.models import IntegrationConnection
from apps.integrations.services.connections import load_connection_access
from apps.integrations.warehouse.yc.api.client import YcRequestsError
from apps.integrations.warehouse.yc.warehouses import (
    get_warehouses as get_yc_warehouses,
)


class WarehouseQueryError(Exception):
    """服务商查仓失败，供调用方区分超时和其他上游错误。"""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


# 查仓实现接收连接编号、凭据版本和凭据，统一返回 warehouse_code、name、site_code。
_WAREHOUSE_QUERIES = {
    IntegrationConnection.Provider.YC: get_yc_warehouses,
}


def get_warehouses(connection_id: int) -> tuple[IntegrationConnection, list[dict]]:
    """按连接选择服务商，返回连接和统一格式的仓库清单。"""
    connection, credentials, credential_version = load_connection_access(connection_id)
    query = _WAREHOUSE_QUERIES.get(connection.provider_code)
    if query is None:
        raise ValidationError({"provider_code": "该服务商暂不支持查询仓库。"})

    try:
        warehouses = query(
            connection_id=connection.pk,
            credential_version=credential_version,
            credentials=credentials,
        )
    except YcRequestsError as exc:
        code = "warehouse_query_timeout" if exc.code == "yc_timeout" else "warehouse_query_failed"
        raise WarehouseQueryError(code) from None

    return connection, warehouses
