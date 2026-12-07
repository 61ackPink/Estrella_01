"""
-*- coding: utf-8 -*-
@File  : warehouses.py
@Author: 61ackPink
@Time : 2026/12/7 16:45
@Desc : 从元仓取得仓库清单
"""

from apps.integrations.warehouse.provider.yc.api.client import (
    YcClient,
    YcRequestsError,
)
from apps.integrations.warehouse.provider.yc.config import url_config


def customer_warehouser(client: YcClient, *, connection_id: int, credential_version: str, app_key: str, app_secret: str,) -> list[dict]:
    """
    查询当前元仓账号开通的仓库，返回元仓原始记录
    Args:
        client:
        connection_id:
        credential_version:
        app_key:
        app_secret:

    Returns:

    """
    # 1、请求查询地址
    url = url_config.api_config["customer_warehouses"]["url"]
    # 2. 用当前连接的授权发起查询，查仓接口接收空字典
    response = client.auth_post(
        url,
        {},
        connection_id=connection_id,
        credential_version=credential_version,
        app_key=app_key,
        app_secret=app_secret,
    )
    # 3. 取出仓库列表，校验每条记录都有非空的仓库编码
    warehouse_list = response.get("data")
    if not isinstance(warehouse_list, list):
        raise YcRequestsError("yc_invalid_response", "元仓仓库响应缺少有效的列表。")
    for warehouse in warehouse_list:
        if not isinstance(warehouse, dict):
            raise YcRequestsError("yc_invalid_response", "元仓仓库记录格式不正确。")

        code = warehouse.get("code")
        if not isinstance(code, str) or not code.strip():
            raise YcRequestsError("yc_invalid_response", "元仓仓库记录缺少有效的编码。")

    return warehouse_list

if __name__ == '__main__':
    warehouse_list = customer_warehouser(
        YcClient(),
        connection_id=0,
        credential_version="manual-test",
        app_key="yc_anV6uQl8WiuiVt1lAfiJBCOim",
        app_secret = "HE36cu0YntY1mVTiYuRK5VUvxM8O",
    )
    print(f"查仓成功，共 {len(warehouse_list)} 个仓库。")
    print(warehouse_list)