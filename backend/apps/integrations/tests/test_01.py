"""
-*- coding: utf-8 -*-
@File  : test_01.py
@Author: 61ackPink
@Time : 2026/12/9 11:02
@Desc : 
"""
import os

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.development")
django.setup()
from time import perf_counter
from unittest.mock import patch

from apps.integrations.warehouse.yc.config import http_config
from apps.integrations.services.connections import load_connection_access
from apps.integrations.warehouse.yc.stock import get_stock
from apps.integrations.warehouse.yc.products import get_product_page, get_product_list
from apps.integrations.warehouse import query
from datetime import date
from apps.integrations.warehouse.yc.bundles import get_bundle_page
from apps.integrations.warehouse.yc.web.auth import login


def test_get_stock_1():
    """
    获取所有库存测试
    Returns:

    """
    connection_id = 7
    code = "055"

    connection, credentials, credential_version = load_connection_access(connection_id)

    result = get_stock(
        connection_id=connection.pk,
        credential_version=credential_version,
        credentials=credentials,
        code=code,
    )

    print(f"元仓报告的总条数：{result['count']}")
    print(f"实际拿到的明细数：{len(result['results'])}")
    print(f"读取完成时间：{result['fetched_at']}")

    if result["results"]:
        # print(f"最后一条明细的客户 SKU：{result['results'][-1].get('customerSku')}")
        print(result)


def test_get_product_detail():
    connection_id = 7
    code = "055"

    connection, credentials, credential_version = load_connection_access(connection_id)

    detail = get_product_detail(
        connection_id=connection.pk,
        credential_version=credential_version,
        credentials=credentials,
        product_sku="SET-001",
    )

    print(detail)


def test_get_product_list():
    connection_id = 7
    code = "055"

    connection, credentials, credential_version = load_connection_access(connection_id)

    response = get_product_list(
        connection_id=connection.pk,
        credential_version=credential_version,
        credentials=credentials,
    )

    print(response)


def test_get_product():
    connection_id = 7
    code = "055"

    connection, credentials, credential_version = load_connection_access(connection_id)
    res = query.get_products(connection_id=connection_id, code=code)

    print(res)



def test_get_bundle_page():
    """
    使用真实元仓账号查询一页组合关系

    Returns:
        None，只打印分页统计。
    """
    connection_id = 7
    start_date = date(2026, 9, 10)
    end_date = date(2026, 12, 1)

    # 1. 读取元仓连接保存的网页登录凭据。
    connection, credentials, _ = load_connection_access(connection_id, auth_type="web")
    if connection.provider_code != "yc":
        raise ValueError("请选择元仓连接。")

    # 2. 登录元仓，获取 Web Token。
    token = login(
        username=credentials["username"],
        password=credentials["password"],
    )

    # 3. 查询第 1 页组合关系，只打印条数。
    result = get_bundle_page(
        token=token,
        start_date=start_date,
        end_date=end_date,
        page=1,
    )

    print("元仓报告的总条数", result["total"])
    print("本页实际条数", len(result["list"]))


def test_get_bundle_list():
    """
    验证指定日期范围内的组合关系能否完整读取

    Returns:
        None，只打印元仓总条数和实际读取条数。
    """
    connection_id = 7
    start_date = date(2026, 9, 10)
    end_date = date(2026, 12, 30)

    # 1. 按连接读取指定日期范围内的全部组合。
    connection, result = query.get_bundles(
        connection_id,
        start_date=start_date,
        end_date=end_date,
    )

    # 2. 核对连接和汇总后的条数。
    assert connection.pk == connection_id
    count = result["count"]
    actual_count = len(result["results"])

    print("组合总条数", count)
    print("实际读取的总条数", actual_count)
    assert count == actual_count, f"组合条数不一致，预期 {count} 条，实际 {actual_count} 条。"
    print(result.get("results", [])[:5])


def test_get_stock():
    connection_id = 7
    code = "055"
    response = query.get_stock(connection_id=connection_id, code=code)
    # print(response)


def test_stock_concurrency():
    """对比元仓库存串行与并发查询的实际耗时。"""

    connection_id = 7
    code = "055"

    # 临时将每页数量改为 2 条，模拟多页库存查询。
    with patch("apps.integrations.warehouse.yc.stock.STOCK_PAGE_SIZE", 2):

        for workers in (1, 2, 3, 4, 5):
            with patch.dict(http_config.CONCURRENT_WORKERS, {"stock_page": workers}):

                # 1. 记录开始时间。
                start_time = perf_counter()

                # 2. 查询整仓库存。
                _, stock = query.get_stock(connection_id, code)

                # 3. 计算耗时。
                elapsed_ms = (perf_counter() - start_time) * 1000

                # 4. 输出测试结果。
                print(f"并发数量：{workers}")
                print(f"库存总数：{stock['count']}")
                print(f"实际获取：{len(stock['results'])}")
                print(f"查询耗时：{elapsed_ms:.2f}ms")
                print("=" * 40)

if __name__ == '__main__':
    # test_get_stock()
    # test_get_product_list()
    # test_get_product()

    # test_get_bundle_page()
    # test_get_bundle_list()

    # test_get_stock()
    test_stock_concurrency()
    pass

