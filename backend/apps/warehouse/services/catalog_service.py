"""
-*- coding: utf-8 -*-
@File  : catalog_service.py
@Author: 61ackPink
@Time : 2026/12/7 17:06
@Desc : 校验统一格式的仓库清单
"""

def validate_catalog(warehouses: list[dict]) -> None:
    """检查同一条连接的仓库清单，发现重复编码时抛出 ValueError。"""
    seen_codes: set[str] = set()

    for warehouse in warehouses:
        code = warehouse["warehouse_code"]

        if code in seen_codes:
            raise ValueError(f"仓库清单中存在重复编码：{code}")

        seen_codes.add(code)


def compare_catalogs(current: list[dict], incoming: list[dict], ) -> dict[str, list[dict]]:
    """
    对比同一条连接的本地清单和新清单
    Args:
        current:
        incoming:

    Returns:

    """
    # 1. 先检查两份清单，避免重复编码影响对比。
    validate_catalog(current)
    validate_catalog(incoming)

    current_by_code = {row["warehouse_code"]: row for row in current}
    incoming_codes = {row["warehouse_code"] for row in incoming}

    # 2. 找出新增的仓库，以及名称或站点发生变化的仓库。
    added = []
    updated = []

    for row in incoming:
        code = row["warehouse_code"]
        existing = current_by_code.get(code)

        if existing is None:
            added.append(row)
        elif (
            existing.get("name") != row.get("name")
            or existing.get("site_code") != row.get("site_code")
        ):
            updated.append(row)

    # 3. 找出本地已有、本次清单里没出现的仓库。
    missing = [
        row for row in current
        if row["warehouse_code"] not in incoming_codes
    ]

    return {
        "added": added,
        "updated": updated,
        "missing": missing,
    }
