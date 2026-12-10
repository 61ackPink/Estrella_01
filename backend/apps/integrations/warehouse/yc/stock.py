"""
-*- coding: utf-8 -*-
@File  : stock.py
@Author: 61ackPink
@Time : 2026/12/8 17:59
@Desc : 获取元仓的库存数据
"""

from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.integrations.warehouse.yc.api.client import (
    YcClient,
    YcRequestsError,
)
from apps.integrations.warehouse.yc.mappers.stock import map_stock
from apps.integrations.warehouse.yc.config import (
    url_config,
    http_config
)
from apps.integrations.warehouse.yc.api.pagination import (
    validate_page,
    read_all_pages,
)


STOCK_PAGE_SIZE = http_config.MAX_PAGE_SIZE


def get_stock_page(*, connection_id: int, credential_version: str, credentials: dict, code: str, page: int,) -> dict:
    """
    查询指定仓库的一页库存，返回元仓的完整分页数据
    Args:
        connection_id:
        credential_version:
        credentials:
        code:
        page:

    Returns:

    """
    # 1. 检查仓库编码和分页参数。
    if not isinstance(code, str) or not code.strip():
        raise ValidationError({"code": "请填写仓库编码。"})

    if type(page) is not int or page < 1:
        raise ValidationError({"page": "页码必须是大于等于 1 的整数。"})

    # 2. 交给客户端处理授权，并查询指定仓库的一页库存。
    response = YcClient().auth_post(
        url=url_config.api_config["stock_list"]["url"],
        payload={
            "warehouseCode": code,
            "page": page,
            "prePage": STOCK_PAGE_SIZE,
        },
        connection_id=connection_id,
        credential_version=credential_version,
        credentials=credentials,
    )

    # 3. 核对页码和分页结构，返回元仓的原始数据。
    return validate_page(
        response.get("data"),
        page=page,
        page_size=STOCK_PAGE_SIZE,
    )


def get_stock(*, connection_id: int, credential_version: str, credentials: dict, code: str,) -> dict:
    """
    获取指定仓库的全部库存数据
    Args:
        connection_id:
        credential_version:
        credentials:
        code:

    Returns:

    """

    count, rows = read_all_pages(
        get_stock_page,
        page_size=STOCK_PAGE_SIZE,
        connection_id=connection_id,
        credential_version=credential_version,
        credentials=credentials,
        code=code,
    )

    return {
        "count": count,
        "results": map_stock(rows, code=code),
        "fetched_at": timezone.localtime().isoformat(),
    }


# def get_stock(*, connection_id: int, credential_version: str, credentials: dict, code: str,) -> dict:
#     """
#     获取指定仓库的全部库存数据
#     Args:
#         connection_id:
#         credential_version:
#         credentials:
#         code:
#
#     Returns:
#
#     """
#     # 1. 先读取第 1 页，根据总条数计算页数。
#     query = {
#         "connection_id": connection_id,
#         "credential_version": credential_version,
#         "credentials": credentials,
#         "code": code,
#     }
#     first_page = get_stock_page(page=1, **query)
#     count = first_page["total"]
#     rows = list(first_page["list"])
#
#     if len(rows) != min(count, STOCK_PAGE_SIZE):
#         raise YcRequestsError("yc_invalid_response", "元仓返回的库存首页不完整。")
#
#     # 计算总页数
#     total_pages = (count + STOCK_PAGE_SIZE - 1) // STOCK_PAGE_SIZE
#
#     # 2. 读取后续页，核对总数和条数后合并原始明细。
#     for page in range(2, total_pages + 1):
#         current_page = get_stock_page(page=page, **query)
#
#         if current_page["total"] != count:
#             raise YcRequestsError("yc_page_total_changed","读取期间库存明细总数已变化，请重新查询。",)
#
#         expected_rows = min(STOCK_PAGE_SIZE, count - (page - 1) * STOCK_PAGE_SIZE)
#         if len(current_page["list"]) != expected_rows:
#             raise YcRequestsError("yc_invalid_response", "元仓返回的库存分页不完整。")
#
#         rows.extend(current_page["list"])
#
#     # 3. 读齐后一次性整理字段，返回整仓明细。
#     if len(rows) != count:
#         raise YcRequestsError("yc_invalid_response", "库存明细条数与总数不一致。")
#
#     return {
#         "count": count,
#         "results": map_stock(rows, code=code),
#         "fetched_at": timezone.localtime().isoformat(),
#     }
