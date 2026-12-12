"""
-*- coding: utf-8 -*-
@File  : bundles.py
@Author: 61ackPink
@Time : 2026/12/12 10:08
@Desc : 获取商品组合
"""

from datetime import date, timedelta
from django.core.exceptions import ValidationError
from apps.integrations.warehouse.yc.common.pagination import (
    validate_page,
    read_all_pages,
)
from apps.integrations.warehouse.yc.web.auth import login
from apps.integrations.warehouse.yc.common.http import YcRequestsError
from apps.integrations.warehouse.yc.config import http_config, url_config
from apps.integrations.warehouse.yc.mappers.bundles import map_bundles
from apps.integrations.warehouse.yc.web.client import post


# 时间读取范围
BUNDLE_RANGE_DAYS = http_config.MAX_RANGE_DAYS
# 每页读取数量
BUNDLE_PAGE_SIZE = http_config.MAX_PAGE_SIZE

def get_bundle_page(*, token: str, start_date: date, end_date: date, page: int = 1,) -> dict:
    """
    按创建日期读取一页元仓组合关系，返回原始分页数据
    Args:
        token:
        start_date:
        end_date:
        page:

    Returns:

    """

    # 1. 校验日期范围和分页参数。
    if not 1 <= (end_date - start_date).days + 1 <= BUNDLE_RANGE_DAYS:
        raise ValueError(f"组合查询日期范围应为 1 至 {BUNDLE_RANGE_DAYS} 天。")

    # 校验页码
    if type(page) is not int or page < 1:
        raise ValidationError({"page": "页码必须是大于等于 1 的整数。"})

    # 2. 按元仓网页的字段顺序构造请求体。
    payload = {
        "createdAt": [
            f"{start_date.isoformat()} 00:00:00",
            f"{end_date.isoformat()} 23:59:59",
        ],
        "matchType": "exact",
        "searchType": "originSkuName",
        "page": page,
        "prePage": BUNDLE_PAGE_SIZE,
    }
    response = post(
        url_config.web_config["bundle_list"]["url"],
        payload,
        authorization=f"Bearer {token}",
    )

    # 3. 校验业务状态，再核对分页结构。
    state = response.get("state")
    if state == "000429":
        raise YcRequestsError("yc_web_bundle_rate_limited", "元仓组合查询过于频繁，请稍后重试。")
    if state != http_config.SUCCESS_STATE:
        raise YcRequestsError("yc_web_bundle_rejected", "元仓未能返回组合清单，请检查网页账号权限。")

    return validate_page(response.get("data"), page=page, page_size=BUNDLE_PAGE_SIZE)


def get_bundle_list(*, credentials: dict, start_date: date, end_date: date,) -> dict:
    """
    按日期分段读取元仓组合关系

    Args:
        credentials: 元仓网页登录凭据。
        start_date: 创建日期起点，包含当天。
        end_date: 创建日期终点，包含当天。

    Returns:
        包含 count 和 results 的字典，results 为转换后的组合记录。
    """

    # 接原来的日期分段代码，实际注释编号顺延。
    # 1. 校验整个采集范围。
    if end_date < start_date:
        raise ValueError("结束日期不能早于起始日期。")

    # 登录一次，供所有日期段和分页共用。
    token = login(
        username=credentials["username"],
        password=credentials["password"],
    )

    # 2. 每段最多查 90 天，起止日期都算在这一段内。
    results = []
    range_start = start_date

    while range_start <= end_date:
        range_end = range_start + timedelta(days=min(
            (end_date - range_start).days,
            BUNDLE_RANGE_DAYS - 1,
        ))

        # 3. 读完当前日期段的所有页，再合并明细。
        _, rows = read_all_pages(
            get_bundle_page,
            page_size=BUNDLE_PAGE_SIZE,
            token=token,
            start_date=range_start,
            end_date=range_end,
        )
        results.extend(rows)

        # 4. 下一段从当前段结束的次日开始，避免重复查询边界日期。
        if range_end == end_date:
            break

        range_start = range_end + timedelta(days=1)

    # 5. 全部日期段读完后，统一转换组合和子件字段。
    bundles = map_bundles(results)
    return {
        "count": len(bundles),
        "results": bundles,
    }
