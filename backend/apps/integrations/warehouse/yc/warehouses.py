"""
-*- coding: utf-8 -*-
@File  : warehouses.py
@Author: 61ackPink
@Time  : 2026/12/7
@Desc  : 查询元仓仓库并转换为统一的仓库资料
"""

from apps.integrations.warehouse.yc.api.client import YcClient
from apps.integrations.warehouse.yc.common.http import YcRequestsError
from apps.integrations.warehouse.yc.config import url_config
from apps.integrations.warehouse.yc.mappers.warehouses import map_warehouses


def get_warehouses(*, connection_id: int, credential_version: str, credentials: dict,) -> list[dict]:
    """
    用元仓连接查询仓库，返回统一格式的仓库清单
    Args:
        connection_id:
        credential_version:
        credentials:

    Returns:

    """
    # 1. 交给客户端处理授权并发送查仓请求
    response = YcClient().auth_post(
        url_config.api_config["customer_warehouses"]["url"],
        {},
        connection_id=connection_id,
        credential_version=credential_version,
        credentials=credentials,
    )

    # 2. 检查元仓返回的仓库列表。
    rows = response.get("data")
    if not isinstance(rows, list):
        raise YcRequestsError("yc_invalid_response", "元仓仓库响应缺少有效的列表。")


    return map_warehouses(rows)



if __name__ == "__main__":
    print(f"查仓成功，共 {len(rows)} 个仓库。")
