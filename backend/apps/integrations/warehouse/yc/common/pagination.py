"""
-*- coding: utf-8 -*-
@File  : pagination.py
@Desc  : 读取并合并元仓分页数据
"""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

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


def read_all_pages(get_page: Callable[..., dict], *, page_size: int, max_workers: int = 1, **query,) -> tuple[int, list[dict]]:
    """
    先读取首页，再按配置读取后续页，按页码顺序合并明细。
    Args:
        get_page: 获取单页数据的方法
        page_size: 单页最大值
        max_workers: 每次查询最多同时请求的页数，默认串行。
        **query: 传给单页查询函数的业务参数。

    Returns:

        首页报告的总条数和全部原始明细。
    """
    if type(max_workers) is not int or max_workers < 1:
        raise ValueError("分页并发数必须是正整数。")

    # 1. 读取首页，核对条数并计算总页数。
    first_page = get_page(page=1, **query)
    count = first_page["total"]
    rows = list(first_page["list"])

    if len(rows) != min(count, page_size):
        raise YcRequestsError("yc_invalid_response", "元仓返回的首页条数不正确。")

    total_pages = (count + page_size - 1) // page_size

    # 2. 串行和并发共用同一套完整性检查。
    def read_page(page: int) -> list[dict]:
        current_page = get_page(page=page, **query)

        if current_page["total"] != count:
            raise YcRequestsError("yc_page_total_changed", "读取期间数据总数已变化，请重新查询。")

        page_rows = current_page["list"]
        expected_rows = min(page_size, count - (page - 1) * page_size)
        # 校验当前页数据
        if len(page_rows) != expected_rows:
            raise YcRequestsError("yc_invalid_response", f"元仓返回的第 {page} 页条数不正确。")

        return page_rows

    # 3. 最多只剩一页时，直接在当前线程读取。
    if max_workers == 1 or total_pages <= 2:
        for page in range(2, total_pages + 1):
            rows.extend(read_page(page))
        return count, rows

    # 4. 每批只提交并发上限内的页数。map 按传入顺序返回，失败时停止后续批次。
    with ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="yc-page") as pool:
        for start in range(2, total_pages + 1, max_workers):
            pages = range(start, min(start + max_workers, total_pages + 1))
            for page_rows in pool.map(read_page, pages):
                rows.extend(page_rows)

    return count, rows
