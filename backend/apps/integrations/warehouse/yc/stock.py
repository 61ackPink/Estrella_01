"""
-*- coding: utf-8 -*-
@File  : stock.py
@Author: 61ackPink
@Time : 2026/12/8 17:59
@Desc : 获取元仓的库存数据
"""

from django.core.exceptions import ValidationError
from apps.integrations.warehouse.yc.api.client import (
    YcClient,
    YcRequestsError,
)
from apps.integrations.warehouse.yc.config import url_config

from django.utils import timezone

from apps.integrations.warehouse.yc.mappers.stock import map_stock_page

def get_stock_page(*, connection_id: int, credential_version: str, credentials: dict, code: str, page: int, page_size: int,) -> dict:
    """
    查询指定仓库的一页库存，返回元仓的完整分页数据
    Args:
        connection_id:
        credential_version:
        credentials:
        code:
        page:
        page_size:

    Returns:

    """
    # 1. 检查仓库编码和分页参数。
    if not isinstance(code, str) or not code.strip():
        raise ValidationError({"code": "请填写仓库编码。"})

    if type(page) is not int or page < 1:
        raise ValidationError({"page": "页码必须是大于等于 1 的整数。"})

    if type(page_size) is not int or page_size < 1:
        raise ValidationError({"page_size": "每页条数必须是大于等于 1 的整数。"})

    # 2. 交给客户端处理授权，并查询指定仓库的一页库存。
    response = YcClient().auth_post(
        url_config.api_config["stock_list"]["url"],
        {
            "warehouseCode": code,
            "page": page,
            "prePage": page_size,
        },
        connection_id=connection_id,
        credential_version=credential_version,
        credentials=credentials,
    )

    # 3. 检查分页结构，返回整页库存数据。
    data = response.get("data")
    if (
            not isinstance(data, dict)
            or not isinstance(data.get("list"), list)
            or type(data.get("total")) is not int
            or data["total"] < 0
    ):
        raise YcRequestsError(
            "yc_invalid_response",
            "元仓库存响应缺少有效的分页数据。",
        )

    return data


def get_stock(*, connection_id: int, credential_version: str, credentials: dict, code: str, page_size: int,) -> dict:
    """
    获取指定仓库的全部库存数据
    Args:
        connection_id:
        credential_version:
        credentials:
        code:
        page_size:

    Returns:

    """
    query = {
        "connection_id": connection_id,
        "credential_version": credential_version,
        "credentials": credentials,
        "code": code,
        "page_size": page_size,
    }
    # 1. 读取第 1 页，根据元仓实际返回的每页条数计算总页数。
    first_page = map_stock_page(get_stock_page(page=1, **query), code=code)
    count = first_page["count"]
    actual_page_size = first_page["page_size"]
    results = list(first_page["results"])

    if first_page["page"] != 1 or len(results) != min(count, actual_page_size):
        raise YcRequestsError("yc_invalid_response", "元仓返回的库存首页不完整。")

    # 计算总页数
    total_pages = (count + actual_page_size - 1) // actual_page_size

    # 2. 读取后续页，核对分页信息后按顺序合并。
    for page in range(2, total_pages + 1):
        current_page = map_stock_page(get_stock_page(page=page, **query), code=code)

        if current_page["count"] != count:
            raise YcRequestsError(
                "yc_stock_total_changed",
                "读取期间库存明细总数已变化，请重新查询。",
            )

        expected_rows = min(actual_page_size, count - (page - 1) * actual_page_size)
        if (
                current_page["page"] != page
                or current_page["page_size"] != actual_page_size
                or len(current_page["results"]) != expected_rows
        ):
            raise YcRequestsError("yc_invalid_response", "元仓返回的库存分页不完整。")

        results.extend(current_page["results"])

    # 3. 读齐后返回整仓明细。
    if len(results) != count:
        raise YcRequestsError("yc_invalid_response", "库存明细条数与总数不一致。")

    return {
        "count": count,
        "results": results,
        "fetched_at": timezone.localtime().isoformat(),
    }

if __name__ == '__main__':
    pass