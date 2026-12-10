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
        page_size=100,
    )

    print(f"元仓报告的总条数：{result['count']}")
    print(f"实际拿到的明细数：{len(result['results'])}")
    print(f"读取完成时间：{result['fetched_at']}")

    if result["results"]:
        # print(f"最后一条明细的客户 SKU：{result['results'][-1].get('customerSku')}")
        print(result)


if __name__ == '__main__':
    test_get_stock()
    pass