"""
-*- coding: utf-8 -*-
@File  : products.py
@Author: 61ackPink
@Time : 2026/12/10 11:33
@Desc : 查询元仓商品
"""

from django.core.exceptions import ValidationError

from apps.integrations.warehouse.yc.api.client import YcClient
from apps.integrations.warehouse.yc.mappers.products import map_products
from apps.integrations.warehouse.yc.config import (
    url_config,
    http_config
)
from apps.integrations.warehouse.yc.common.pagination import (
    validate_page,
    read_all_pages,
)

# 每页读取数量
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
        max_workers=http_config.CONCURRENT_WORKERS.get("product_page"),
        connection_id=connection_id,
        credential_version=credential_version,
        credentials=credentials,
    )

    return {
        "count": count,
        "results": map_products(rows),
    }
