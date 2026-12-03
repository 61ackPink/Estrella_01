"""
-*- coding: utf-8 -*-
@File  : collector.py
@Author: 61ackPink
@Time  : 2026/12/03
@Desc  : 按创建日期分段读取和转换元仓组合关系
"""

from datetime import date, timedelta

from apps.data_collectors.collectors.yc.client import read_bundle_mapping_response
from apps.data_collectors.collectors.yc.config import config
from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.providers.yc.services.bundle_mappings import map_bundle_record


def _read_bundle_start_day() -> date:
    """
    读取未指定起始日期时使用的采集配置。

    Returns:
        bundle_config.start_day 对应的日期。
    """
    try:
        return date.fromisoformat(config["bundle_config"]["start_day"])
    except (TypeError, ValueError):
        raise ConnectionServiceError("bundle_start_day_invalid", "组合采集起始日期格式应为 YYYY-MM-DD。") from None


def split_bundle_date_ranges(end_date: date, start_date: date | None = None) -> list[tuple[date, date]]:
    """
    按元仓允许的天数切分采集范围，日期段首尾都包括当天。

    Args:
        end_date: 这次采集的结束日。
        start_date: 这次采集的起始日，省略时读取配置。

    Returns:
        按日期从早到晚排列的起止日期列表。
    """
    if start_date is None:
        start_date = _read_bundle_start_day()
    date_count = (end_date - start_date).days + 1
    if date_count < 1:
        raise ConnectionServiceError("bundle_date_range_invalid", "组合查询的结束日期不能早于起始日期。")

    max_date_range_days = config["bundle_config"]["max_data_range_days"]
    if type(max_date_range_days) is not int or max_date_range_days < 1:
        raise ConnectionServiceError("bundle_range_limit_invalid", "组合采集的每段天数必须是正整数。")
    ranges = []
    for offset in range(0, date_count, max_date_range_days):
        range_start = start_date + timedelta(days=offset)
        # 首尾都计入本段，下一段从结束日的次日开始。
        range_end_offset = min(offset + max_date_range_days, date_count) - 1
        range_end = start_date + timedelta(days=range_end_offset)
        ranges.append((range_start, range_end))
    return ranges


def build_bundle_page_query(start_date: date | None, end_date: date, page: int, page_size: int) -> dict:
    """
    准备元仓按创建日期查询组合的分页参数。

    Args:
        start_date: 创建日期的起始日，包含当天。传 None 时用配置里的初始采集日期。
        end_date: 创建日期的结束日，包含当天。
        page: 从 1 开始的页码。
        page_size: 每页组合数。

    Returns:
        按元仓网页顺序构造的请求体。
    """
    if start_date is None:
        start_date = _read_bundle_start_day()
    date_count = (end_date - start_date).days + 1
    max_date_range_days = config["bundle_config"]["max_data_range_days"]
    if not 1 <= date_count <= max_date_range_days:
        raise ConnectionServiceError("bundle_date_range_invalid", f"组合查询日期范围应为 1 至 {max_date_range_days} 天。")
    if page < 1 or page_size < 1:
        raise ConnectionServiceError("bundle_pagination_invalid", "页码和每页条数必须大于 0。")

    # 只按创建日期收集这一页。网页的匹配模式沿用成功实测的请求格式。
    return {
        "createdAt": [f"{start_date.isoformat()} 00:00:00", f"{end_date.isoformat()} 23:59:59"],
        "matchType": "exact",
        "searchType": "originSkuName",
        "page": page,
        "prePage": page_size,
    }


def read_bundle_mapping_page(token: str, query: dict) -> dict:
    """
    读取并核对一页组合，把元仓原始记录转成统一结构。

    Args:
        token: 本次网页采集的会话 Token，后续翻页可继续使用。
        query: build_bundle_page_query() 生成的请求体。

    Returns:
        page、page_size、count 和 results。每条记录含组合 SKU、子件用量和来源时间。
    """
    data = read_bundle_mapping_response(query, token).get("data")
    page, page_size = query["page"], query["prePage"]
    if not isinstance(data, dict):
        raise ConnectionServiceError("bundle_page_invalid", "元仓组合分页响应不完整。")
    rows, count = data.get("list"), data.get("total")
    if (
        type(count) is not int or count < 0
        or type(data.get("page")) is not int or data["page"] != page
        or type(data.get("prePage")) is not int or data["prePage"] != page_size
        or not isinstance(rows, list)
        or len(rows) != min(page_size, max(0, count - (page - 1) * page_size))
    ):
        raise ConnectionServiceError("bundle_page_invalid", "元仓组合分页的页码、总数或条数对不上。")

    results = []
    for row in rows:
        try:
            mapping = map_bundle_record(row)
        except (AttributeError, TypeError, ValueError, OverflowError):
            # 坏记录可能带原始业务数据，只说明转换失败。保留错误，避免把半页当成完整一页。
            raise ConnectionServiceError("bundle_record_invalid", "元仓返回了无法转换的组合记录。") from None
        mapping["source_created_at"] = row.get("createdAt")
        mapping["source_updated_at"] = row.get("updatedAt")
        results.append(mapping)

    return {"page": page, "page_size": page_size, "count": count, "results": results}


def read_bundle_mapping_range(token: str, first_query: dict) -> dict:
    """
    读取一个创建日期段的全部组合，同一个会话用于所有分页。

    Args:
        token: 本次采集已获取的网页会话 Token。
        first_query: 用 build_bundle_page_query() 生成的第一页请求体。

    Returns:
        元仓报告的总条数、实际读取页数和转换后的全部组合。
    """
    first_page = read_bundle_mapping_page(token, first_query)
    count = first_page["count"]
    page_size = first_page["page_size"]
    page_count = max(1, (count + page_size - 1) // page_size)
    results = first_page["results"]

    for page in range(2, page_count + 1):
        # 保持第一页的日期和筛选条件，只换页码。
        current = read_bundle_mapping_page(token, {**first_query, "page": page})
        if current["count"] != count:
            raise ConnectionServiceError("bundle_range_changed", "采集期间组合总数已变化，请重新读取。")
        results.extend(current["results"])

    # 翻页时即使总数没变，也可能一条跳过、一条重复。重复 ID 时整段作废。
    unique_ids = {row["external_id"] for row in results}
    if len(unique_ids) != len(results):
        raise ConnectionServiceError("bundle_range_duplicate", "元仓组合列表返回了重复记录，请重新读取。")

    return {"count": count, "page_count": page_count, "results": results}
