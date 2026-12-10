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
from apps.integrations.services.connections import load_connection_access
from apps.integrations.warehouse.yc.stock import get_stock
from apps.integrations.warehouse.yc.products import get_product_page, get_product_list
from apps.integrations.warehouse import query


def test_get_stock():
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

if __name__ == '__main__':
    # test_get_stock()
    # test_get_product_list()
    test_get_product()
    pass
