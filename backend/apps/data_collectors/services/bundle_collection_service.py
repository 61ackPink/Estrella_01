"""
-*- coding: utf-8 -*-
@File  : bundle_collection_service.py
@Author: 61ackPink
@Time  : 2026/12/03
@Desc  : 使用已保存的网页账号只读采集组合关系
"""

from datetime import date

from apps.data_collectors.collectors.yc.bundles.collector import (
    build_bundle_page_query,
    read_bundle_mapping_page,
    read_bundle_mapping_range,
)
from apps.data_collectors.collectors.yc.client import login
from apps.data_collectors.services.web_account_service import read_web_account
from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.models import OverseasWarehouseConnection
from apps.overseas_warehouse.services.connection_access import get_active_connection


def collect_bundle_page(connection_id: int, start_date: date, end_date: date, *, page=1, page_size=20) -> dict:
    """
    使用指定连接的网页账号，按创建日期读取一页组合关系。

    Args:
        connection_id: 要采集的启用连接 ID。
        start_date: 创建日期范围的起始日，包含当天。
        end_date: 创建日期范围的结束日，包含当天。
        page: 页码，默认第 1 页。
        page_size: 每页条数，默认 20。

    Returns:
        元仓总条数和当前页的组合关系。该函数只读取，不写入组合表。
    """
    query = build_bundle_page_query(start_date, end_date, page, page_size)
    return read_bundle_mapping_page(_login_for_bundle_collection(connection_id), query)


def collect_bundle_date_range(
    connection_id: int, *, end_date: date, start_date: date | None = None, page_size: int = 20,
) -> dict:
    """
    使用指定连接的网页账号，读取一个创建日期段里的全部组合。

    Args:
        connection_id: 要采集的启用连接 ID。
        end_date: 创建日期范围的结束日，包含当天。
        start_date: 创建日期范围的起始日。省略时用元仓采集配置的 start_day。
        page_size: 每页条数，默认 20。

    Returns:
        该日期段的组合总条数、读取页数和组合关系列表，供后续同步使用。
    """
    first_query = build_bundle_page_query(start_date, end_date, page=1, page_size=page_size)
    token = _login_for_bundle_collection(connection_id)
    return read_bundle_mapping_range(token, first_query)


def _login_for_bundle_collection(connection_id: int) -> str:
    """
    确认该连接支持组合采集，再用它的网页账号登录。

    Args:
        connection_id: 这次要采集组合的海外仓连接 ID。

    Returns:
        本次组合采集可使用的网页会话 Token。
    """
    connection = get_active_connection(connection_id)
    if connection.provider_code != OverseasWarehouseConnection.Provider.YUANCANG:
        raise ConnectionServiceError("bundle_collector_unsupported", "这个服务商暂未接入组合采集。")
    return login(*read_web_account(connection_id))
