"""
-*- coding: utf-8 -*-
@File  : stock.py
@Author: 61ackPink
@Time : 2026/12/8 18:31
@Desc : 转换元仓库存分页数据
"""

from apps.integrations.warehouse.yc.api.client import YcRequestsError
from apps.integrations.warehouse.config import field_config
from apps.integrations.warehouse.yc.config.field_config import all_field


def map_stock_page(data: dict, *, code: str) -> dict:
    """
    将元仓的一页库存转换为项目统一的分页格式。

    data 是元仓响应中的 data 字典，code 是本次查询的仓库编码。
    返回总条数、页码、每页条数和转换后的库存明细。
    """
    # 1. 读取并校验元仓分页数据。
    count = data.get("total")
    page = data.get("page")
    page_size = data.get("prePage")
    rows = data.get("list")

    if (
            type(count) is not int
            or count < 0
            or type(page) is not int
            or page < 1
            or type(page_size) is not int
            or page_size < 1
            or not isinstance(rows, list)
    ):
        raise YcRequestsError(
            "yc_invalid_response",
            "元仓库存响应缺少有效的分页数据。",
        )

    # 2. 读取系统字段定义和元仓字段映射。
    stock_fields = field_config["stock"]
    source_fields = all_field["stock"]
    results = []

    for row in rows:
        # 3. 确认这条库存明细属于本次查询的仓库。
        if not isinstance(row, dict) or row.get("warehouseCode") != code:
            raise YcRequestsError(
                "yc_invalid_response",
                "元仓返回的库存明细与请求的仓库不符。",
            )

        # 4. 只补充系统规定的字段
        # result = row.copy() 不再合并
        result = {}

        for field_name, rule in stock_fields.items():
            source_name = source_fields.get(field_name)
            value = row.get(source_name) if source_name is not None else None

            # 只有取到 None 时才补默认值，库存 0 会原样保留。
            if value is None:
                # 没有配置 default，表示这个字段必填。
                if "default" not in rule:
                    raise YcRequestsError(
                        "yc_invalid_response",
                        f"元仓库存明细缺少必填字段 {field_name}。",
                    )
                value = rule["default"]

            result[field_name] = value

        # 5. 商品 SKU 要能用于搜索和查商品详情，空字符串也报错。
        product_sku = result["product_sku"]
        if not isinstance(product_sku, str) or not product_sku.strip():
            raise YcRequestsError(
                "yc_invalid_response",
                "元仓库存明细缺少有效的商品 SKU。",
            )

        results.append(result)

    # 6. 统一分页字段名，返回这一页的库存明细。
    return {
        "count": count,
        "page": page,
        "page_size": page_size,
        "results": results,
    }
