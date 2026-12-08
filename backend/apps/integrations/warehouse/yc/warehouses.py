"""
-*- coding: utf-8 -*-
@File  : warehouses.py
@Author: 61ackPink
@Time  : 2026/12/7
@Desc  : 查询元仓仓库并转换为统一的仓库资料
"""

from django.core.exceptions import ValidationError

from apps.integrations.warehouse.yc.api.client import (
    YcClient,
    YcRequestsError,
)
from apps.integrations.warehouse.yc.config import url_config
from apps.integrations.warehouse.yc.mappers.warehouses import map_warehouses


def get_warehouses(
    *,
    connection_id: int,
    credential_version: str,
    credentials: dict,
) -> list[dict]:
    """用元仓凭据查仓，返回统一格式的仓库清单。"""
    app_key = credentials.get("app_key")
    app_secret = credentials.get("app_secret")
    if (
        not isinstance(app_key, str)
        or not app_key.strip()
        or not isinstance(app_secret, str)
        or not app_secret.strip()
    ):
        raise ValidationError({"credentials": "已保存的元仓凭据不完整。"})

    response = YcClient().auth_post(
        url_config.api_config["customer_warehouses"]["url"],
        {},
        connection_id=connection_id,
        credential_version=credential_version,
        app_key=app_key,
        app_secret=app_secret,
    )
    rows = response.get("data")
    if not isinstance(rows, list):
        raise YcRequestsError("yc_invalid_response", "元仓仓库响应缺少有效的列表。")

    return map_warehouses(rows)


if __name__ == "__main__":
    from getpass import getpass
    rows = get_warehouses(
        connection_id=0,
        credential_version="manual-test",
        credentials={
            "app_key": getpass("元仓 App Key: "),
            "app_secret": getpass("元仓 App Secret: "),
        },
    )
    print(f"查仓成功，共 {len(rows)} 个仓库。")
