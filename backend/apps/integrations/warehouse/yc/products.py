"""
-*- coding: utf-8 -*-
@File  : products.py
@Author: 61ackPink
@Time : 2026/12/10 11:33
@Desc : 根据商品 SKU 查询元仓商品详情
"""

from django.core.exceptions import ValidationError

from apps.integrations.warehouse.yc.api.client import (
    YcClient,
    YcRequestsError,
)
from apps.integrations.warehouse.yc.mappers.products import map_products
from apps.integrations.warehouse.yc.config import (
    url_config,
    http_config
)
from apps.integrations.warehouse.yc.api.pagination import (
    validate_page,
    read_all_pages,
)

PRODUCT_PAGE_SIZE = http_config.MAX_PAGE_SIZE


def get_product_page(*, connection_id: int, credential_version: str, credentials: dict, page: int) -> dict:
    """
    请求指定页的商品列表数据，返回原汁原味的数据
    Args:
        connection_id:
        credential_version:
        credentials:
        page:

    Returns:

    """
    # 1、校验页码，再用当前连接发送请求
    if type(page) is not int or page < 1:
        raise ValidationError({"page": "页码必须是大于等于 1 的整数。"})

    response = YcClient().auth_post(
        url=url_config.api_config["product_list"]["url"],
        payload={
            "page": page,
            "prePage": PRODUCT_PAGE_SIZE
        },
        connection_id=connection_id,
        credential_version=credential_version,
        credentials=credentials,
    )

    # 2、校验库存单页响应，返回原始分页数据。
    return validate_page(
        response.get("data"),
        page=page,
        page_size=PRODUCT_PAGE_SIZE,
    )


def get_product_list(*, connection_id: int, credential_version: str, credentials: dict, ) -> dict:
    """读取全部商品，返回整理后的商品列表。"""
    count, rows = read_all_pages(
        get_product_page,
        page_size=PRODUCT_PAGE_SIZE,
        connection_id=connection_id,
        credential_version=credential_version,
        credentials=credentials,
    )

    return {
        "count": count,
        "results": map_products(rows),
    }

# def get_product_list(*, connection_id: int, credential_version: str, credentials: dict,) -> dict:
#     """
#     获取全部商品列表，合并，按统一格式返回
#     Args:
#         connection_id:
#         credential_version:
#         credentials:
#
#     Returns:
#
#     """
#     # 1. 先读第 1 页，根据总条数计算页数。
#     query = {
#         "connection_id": connection_id,
#         "credential_version": credential_version,
#         "credentials": credentials,
#     }
#     first_page = get_product_page(page=1, **query)
#     count = first_page["total"]
#     rows = list(first_page["list"])
#
#     if len(rows) != min(count, PRODUCT_PAGE_SIZE):
#         raise YcRequestsError("yc_invalid_response", "元仓返回的商品首页条数不正确。")
#
#     # 计算总页数
#     total_pages = (count + PRODUCT_PAGE_SIZE - 1) // PRODUCT_PAGE_SIZE
#
#     # 2. 逐页合并原始商品。读取期间总数变化时，让本次查询失败。
#     for page in range(2, total_pages + 1):
#         current_page = get_product_page(page=page, **query)
#
#         if current_page["total"] != count:
#             raise YcRequestsError("yc_page_total_changed", "读取期间商品总数已变化，请重新查询。")
#
#         expected_rows = min(PRODUCT_PAGE_SIZE, count - (page - 1) * PRODUCT_PAGE_SIZE)
#         if len(current_page["list"]) != expected_rows:
#             raise YcRequestsError("yc_invalid_response", "元仓返回的商品分页条数不正确。")
#
#         # 追加当前页数据
#         rows.extend(current_page["list"])
#
#     # 3. 校验条数，读齐后一次性整理字段。
#     if len(rows) != count:
#         raise YcRequestsError("yc_invalid_response", "读取到的商品条数与总数不一致。")
#
#     return {
#         "count": count,
#         "results": map_products(rows),
#     }
