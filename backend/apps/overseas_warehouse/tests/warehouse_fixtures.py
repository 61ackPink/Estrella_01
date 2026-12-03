"""
-*- coding: utf-8 -*-
@File  : warehouse_fixtures.py
@Author: 61ackPink
@Time  : 2026/12/01
@Desc  : 准备测试用的本地仓库清单
"""

from django.utils import timezone


def seed_synced_warehouses(connection, *warehouses):
    """给测试连接写入已经同步的仓库，验证查询时不用再次找服务商。"""
    for warehouse in warehouses:
        connection.synced_warehouses.update_or_create(
            warehouse_code_key=warehouse["warehouse_code"].casefold(), defaults=warehouse,
        )
    connection.warehouses_synced_at = timezone.now()
    connection.save(update_fields=["warehouses_synced_at"])
