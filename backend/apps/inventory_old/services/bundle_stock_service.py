"""
-*- coding: utf-8 -*-
@File  : bundle_stock_service.py
@Author: 61ackPink
@Time : 2026/12/2 10:13
@Desc : 根据当前仓库库存计算对应的组合商品能组几套
"""

from decimal import Decimal

from apps.inventory_old.services.live_stock_service import (
    WAREHOUSE_STOCK_BATCH_SIZE,
    build_verified_stock_result,
    resolve_stock_source,
)
from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.services.bundle_mapping_service import list_bundle_mappings, read_bundle_mapping


def calculate_bundle_stock(required_quantities:dict[str, int], available_quantities:dict[str, int]) -> int:
    """
    计算库存数量可以组成的组合数量
    Args:
        required_quantities: 每套组合子商品需要多少个，str=sku，int=数量 如：{"SET-001": 1, "HOLD": 1}
        available_quantities: 当前仓库里子商品的数量，str=sku，int=数量 如：{"SET-001": 99, "HOLD": 88}

    Returns:

    """
    bundle_count = []
    for sku, required_quantity in required_quantities.items():
        if required_quantity <= 0:
            raise ValueError(f"子商品 {sku} 每套用量必须大于 0。")

        # 查不到子库存就按 0 算，负库存也无法用于组合
        available_quantity = max(available_quantities.get(sku, 0), 0)
        bundle_count.append(available_quantity // required_quantity)

    return min(bundle_count, default=0)


def read_bundle_stock_list(
    connection_id: int,
    warehouse_code: str,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    """
    读取当前页的组合，并计算每个组合在所选仓库能组几套。

    Args:
        connection_id: 当前选中的海外仓连接 ID。
        warehouse_code: 当前选中的仓库编码，例如 "055"。
        page: 要读取的组合页码，从 1 开始。
        page_size: 每页最多返回多少条组合。

    Returns:
        当前连接、仓库、查询时间和组合分页。results 每条组合都带 available_quantity。
    """
    connection, adapter, warehouse = resolve_stock_source(connection_id, warehouse_code)

    bundle_page = list_bundle_mappings(connection_id, page=page, page_size=page_size)

    # 同一页的组合可能共用子件。先把 SKU 去重，再一起按批查所选仓的库存。
    customer_skus = set()
    for bundle in bundle_page["results"]:
        customer_skus.update(bundle["required_quantities"])
    available_quantities = _read_component_stock(adapter, warehouse, sorted(customer_skus))

    for bundle in bundle_page["results"]:
        bundle["available_quantity"] = calculate_bundle_stock(
            bundle["required_quantities"], available_quantities,
        )

    return build_verified_stock_result(connection, warehouse, **bundle_page)


def read_bundle_stock_detail(*, connection_id: int, warehouse_code: str, bundle_id: int) -> dict:
    """读取组合和子件图片，补上所选仓库的可用库存，再算能组几套。"""
    connection, adapter, warehouse = resolve_stock_source(connection_id, warehouse_code)
    bundle = read_bundle_mapping(connection.pk, bundle_id)

    items = bundle["items"]
    required_quantities = {item["customer_sku"]: item["required_quantity"] for item in items}
    # 复用组合列表的批量查库存，只有当前组合里的子件会发给元仓。
    available_quantities = _read_component_stock(adapter, warehouse, sorted(required_quantities))
    for item in items:
        # 详情展示可用于组套的整件数，缺少库存或库存为负时都显示 0。
        item["available_quantity"] = max(available_quantities.get(item["customer_sku"], 0), 0)

    bundle["available_quantity"] = calculate_bundle_stock(required_quantities, available_quantities)
    return build_verified_stock_result(connection, warehouse, **bundle)


def _read_component_stock(adapter, warehouse: dict, customer_skus: list[str]) -> dict[str, int]:
    """
    按子件 SKU 读取当前仓库的可用库存。

    Args:
        adapter: 当前连接对应的服务商适配器。
        warehouse: 已校验的仓库资料，包含仓库编码和所属站点。
        customer_skus: 当前组合需要查询的子件 SKU。

    Returns:
        客户 SKU 到可用库存数量的字典，例如 {"A": 11, "B": 8}。
        仓库没有返回的子件不放进字典，由计算函数按 0 处理。
    """
    available_quantities = {}
    batch_size = WAREHOUSE_STOCK_BATCH_SIZE

    for start in range(0, len(customer_skus), batch_size):
        sku_batch = customer_skus[start:start + batch_size]
        query = {
            "warehouse_code": warehouse["warehouse_code"],
            "site_code": warehouse["site_code"],
            "page_size": batch_size,
            "customer_skus": sku_batch,
        }

        stock_page = adapter.fetch_stock_page(page=1, **query)
        expected_count = stock_page["count"]
        rows = list(stock_page["results"])

        for page in range(2, stock_page["total_pages"] + 1):
            stock_page = adapter.fetch_stock_page(page=page, **query)
            # 翻页期间总数变了，这次清单可能缺行，需要重新查。
            if stock_page["count"] != expected_count:
                raise ConnectionServiceError("stock_total_changed", "子件库存已变化，请重试。")
            rows.extend(stock_page["results"])

        for row in rows:
            quantity = row["available_quantity"]
            if quantity is not None:
                # 同仓客户 SKU 唯一，直接取这一条。子件按整件参与组套。
                available_quantities[row["external_sku"]] = int(Decimal(quantity))

    return available_quantities

if __name__ == '__main__':
    a = calculate_bundle_stock({"A": 1, "B": 2}, {"A": 11, "B": 8})

    print(a)
