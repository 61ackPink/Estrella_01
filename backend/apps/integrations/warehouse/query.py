"""
-*- coding: utf-8 -*-
@File  : query.py
@Author: 61ackPink
@Time : 2026/12/7 20:07
@Desc : 按连接查询第三方仓库和库存
"""

from django.core.exceptions import ValidationError

from apps.integrations.models import IntegrationConnection
from apps.integrations.services.connections import load_connection_access
from apps.integrations.warehouse.error import (
    StockQueryError,
    WarehouseQueryError,
)

from apps.integrations.warehouse.yc.api.client import YcRequestsError

from django.utils.module_loading import import_string

from apps.integrations.warehouse.config import provider_config


def get_warehouses(connection_id: int) -> tuple[IntegrationConnection, list[dict]]:
    """
    获取仓库
        按连接选择服务商，返回连接和统一格式的仓库清单。
    Args:
        connection_id:

    Returns:

    """
    connection, credentials, credential_version = load_connection_access(connection_id)
    # 获取对应服务商的的配置
    provider = provider_config.get(connection.provider_code, {})
    # 获取查询库存的函数路径
    query_path = provider.get("warehouse")
    if query_path is None:
        raise ValidationError({"provider_code": "该服务商暂不支持查询库存。"})

    query = import_string(query_path)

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


def get_stock(connection_id: int, code: str) -> tuple[IntegrationConnection, dict]:
    """
    获取库存
        按连接选择服务商，返回连接和指定仓库的全部库存
    Args:
        connection_id:
        code:

    Returns:

    """
    # 1. 读取已启用的连接及其凭据。
    connection, credentials, credential_version = load_connection_access(connection_id)

    # 2. 按服务商选择库存查询函数。
    # 获取对应服务商的的配置
    provider = provider_config.get(connection.provider_code, {})
    # 获取查询库存的函数路径
    query_path = provider.get("stock")
    if query_path is None:
        raise ValidationError({"provider_code": "该服务商暂不支持查询库存。"})

    query = import_string(query_path)

    # 3. 读取整仓库存，并把服务商错误转换成统一错误。
    try:
        stock = query(
            connection_id=connection.pk,
            credential_version=credential_version,
            credentials=credentials,
            code=code,
        )
    except YcRequestsError as exc:
        raise StockQueryError.from_provider_code(exc.code) from None

    return connection, stock


def get_products(connection_id: int) -> tuple[IntegrationConnection, dict]:
    """
    按连接选择服务商，返回连接和整理后的商品列表
    Args:
        connection_id:
        code:

    Returns:

    """
    # 1. 读取已启用的连接和凭据
    connection, credentials, credential_version = load_connection_access(connection_id)

    # 2. 找到当前服务商的商品查询函数。
    provider = provider_config.get(connection.provider_code, {})
    query_path = provider.get("product")
    if query_path is None:
        raise ValidationError({"provider_code": "该服务商暂不支持查询商品。"})

    query = import_string(query_path)

    # 3. 查询商品列表，把服务商错误转成统一的商品查询异常。
    try:
        products = query(
            connection_id=connection.pk,
            credential_version=credential_version,
            credentials=credentials,
        )
    except YcRequestsError as exc:
        raise ProductQueryError.from_provider_code(exc.code) from None

    return connection, products
