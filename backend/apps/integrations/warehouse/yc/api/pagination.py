"""
-*- coding: utf-8 -*-
@File  : pagination.py
@Desc  : 读取并合并元仓分页数据
"""

from collections.abc import Callable

from apps.integrations.warehouse.yc.common.http import YcRequestsError


def validate_page(data: object, *, page: int, page_size: int) -> dict:
    """
    校验单页响应，返回原始分页数据
    Args:
        data:
        page:
        page_size:

    Returns:

    """
    # 1. 确认 data 是分页字典。
    if not isinstance(data, dict):
        raise YcRequestsError("yc_invalid_response", "元仓响应缺少分页数据。")

    # 2. 核对页码和每页条数，再检查总数和明细列表。
    response_page = data.get("page")
    response_page_size = data.get("prePage")
    total = data.get("total")

    if (
            type(response_page) is not int
            or response_page != page
            or type(response_page_size) is not int
            or response_page_size != page_size
            or type(total) is not int
            or total < 0
            or not isinstance(data.get("list"), list)
    ):
        raise YcRequestsError("yc_invalid_response", "元仓返回的分页数据不正确。")

    return data


def read_all_pages(get_page: Callable[..., dict], *, page_size: int, **query,) -> tuple[int, list[dict]]:
    """
    逐页读取数据，返回总条数和合并后的原始明细
    Args:
        get_page: 获取单页数据的方法
        page_size: 单页最大值
        **query: 凭据，那些

    Returns:

    """
    # 1. 读取首页，核对条数并计算总页数。
    first_page = get_page(page=1, **query)
    count = first_page["total"]
    rows = list(first_page["list"])

    if len(rows) != min(count, page_size):
        raise YcRequestsError("yc_invalid_response", "元仓返回的首页条数不正确。")

    # 计算出总页数
    total_pages = (count + page_size - 1) // page_size

    # 2. 读取后续页，核对总数和当前页条数。
    for page in range(2, total_pages + 1):
        current_page = get_page(page=page, **query)

        if current_page["total"] != count:
            raise YcRequestsError("yc_page_total_changed", "读取期间数据总数已变化，请重新查询。")

        page_rows = current_page["list"]
        expected_rows = min(page_size, count - (page - 1) * page_size)
        # 校验当前页数据
        if len(page_rows) != expected_rows:
            raise YcRequestsError("yc_invalid_response", f"元仓返回的第 {page} 页条数不正确。")

        rows.extend(page_rows)

    # 3. 全部页读齐后返回。
    return count, rows