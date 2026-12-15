"""
-*- coding: utf-8 -*-
@File  : stock.py
@Author: 61ackPink
@Time : 2026/12/8 17:59
@Desc : 获取元仓的库存数据
"""

from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.integrations.warehouse.yc.api.client import YcClient
from apps.integrations.warehouse.yc.mappers.stock import map_stock
from apps.integrations.warehouse.yc.config import (
    url_config,
    http_config
)
from apps.integrations.warehouse.yc.common.pagination import (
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
        max_workers=http_config.CONCURRENT_WORKERS.get("stock_page"),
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
