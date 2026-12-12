"""
-*- coding: utf-8 -*-
@File  : query.py
@Author: 61ackPink
@Time : 2026/12/7 20:07
@Desc : 按连接查询第三方仓库、库存、商品和组合
"""

from datetime import date

from django.core.exceptions import ValidationError
from django.utils.module_loading import import_string

from common.cache.cache import (
    get_cache_key,
    get_or_load,
)

from apps.integrations.models import IntegrationConnection
from apps.integrations.services.connections import load_connection_access
from apps.integrations.warehouse.config import (
    cache_config,
    provider_config,
)
from apps.integrations.warehouse.error import (
    BundleQueryError,
    ProductQueryError,
    StockQueryError,
    WarehouseQueryError,
)
from apps.integrations.warehouse.yc.common.http import YcRequestsError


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
    按连接获取全部商品数据。

    优先读取商品缓存，缓存不存在或过期时，
    调用对应服务商的商品查询接口并更新缓存。

    Args:
        connection_id: 第三方连接 ID。

    Returns:
        connection: 第三方连接对象。
        products: 整理后的商品列表，包含 count 和 results。
    """

    # 1. 读取已启用的连接、凭据和凭据版本。
    connection, credentials, credential_version = load_connection_access(connection_id)

    # 2. 检查当前服务商是否支持商品查询。
    provider = provider_config.get(connection.provider_code, {})
    query_path = provider.get("product")

    if query_path is None:
        raise ValidationError({"provider_code": "该服务商暂不支持查询商品。"})

    # 3. 获取商品缓存配置。
    config = cache_config["product"]

    # 4. 根据服务商、连接 ID 和凭据版本生成缓存标识。
    #    不同连接之间的商品数据相互隔离。
    #    凭据更新后，自动使用新的缓存标识。
    cache_key = get_cache_key(
        *config["prefix"],
        connection.provider_code,
        connection.pk,
        credential_version,
    )

    # 5. 定义商品数据的获取方法。
    #    只有缓存未命中时，才会执行该函数。
    def load_products() -> dict:

        # 根据配置获取当前服务商的商品查询函数。
        query = import_string(query_path)

        # 请求服务商获取全部商品数据。
        try:
            return query(
                connection_id=connection.pk,
                credential_version=credential_version,
                credentials=credentials,
            )

        # 将服务商异常转换为统一的商品查询异常。
        except YcRequestsError as exc:
            raise ProductQueryError.from_provider_code(exc.code) from None

    # 6. 优先读取商品缓存。
    #    缓存未命中时，执行 load_products 并自动写入缓存。
    products = get_or_load(
        cache_key,
        loader=load_products,
        timeout=config["timeout"],
    )

    # 7. 返回连接对象和商品数据。
    return connection, products


def get_bundles(connection_id: int, *, start_date: date, end_date: date,) -> tuple[IntegrationConnection, dict]:
    """
    按连接选择服务商，读取指定日期范围内的组合关系

    Args:
        connection_id: 第三方连接 ID。
        start_date: 采集起始日，包含当天。
        end_date: 采集结束日，包含当天。

    Returns:
        第三方连接和转换后的组合查询结果，结果包含 count 和 results。
    """

    # 1. 校验日期范围，读取已启用连接的网页凭据。
    if end_date < start_date:
        raise ValidationError({"end_date": "结束日期不能早于起始日期。"})

    connection, credentials, _ = load_connection_access(connection_id, auth_type="web")

    # 2. 按服务商配置选择组合查询函数。
    provider = provider_config.get(connection.provider_code, {})
    query_path = provider.get("bundle")
    if query_path is None:
        raise ValidationError({"provider_code": "该服务商暂不支持查询组合关系。"})

    query = import_string(query_path)

    # 3. 获取组合列表，并转换服务商查询异常。
    try:
        bundles = query(
            credentials=credentials,
            start_date=start_date,
            end_date=end_date,
        )
    except YcRequestsError as exc:
        raise BundleQueryError.from_provider_code(exc.code) from None

    return connection, bundles
