"""
-*- coding: utf-8 -*-
@File  : warehouses.py
@Author: 61ackPink
@Time : 2026/12/7 17:21
@Desc : 转换统一仓库字段
"""
from apps.integrations.warehouse.yc.common.http import YcRequestsError
from apps.integrations.warehouse.config import field_config
from apps.integrations.warehouse.yc.config.field_config import all_field


def map_warehouses(rows: list[dict]) -> list[dict]:
    """
    将元仓仓库记录转换为系统统一的仓库资料
    Args:
        rows:

    Returns:

    """
    # 1. 读取系统字段定义和元仓字段映射。
    warehouse_fields = field_config["warehouse"]
    source_fields = all_field["warehouse"]
    warehouses = []

    for row in rows:
        # 2. 每条元仓仓库记录都应该是字典。
        if not isinstance(row, dict):
            raise YcRequestsError(
                "yc_invalid_response",
                "元仓仓库记录格式不正确。",
            )

        # 3. 按配置取值。仓库编码按文本处理，保留前导零。
        warehouse = {}
        for field_name, rule in warehouse_fields.items():
            source_name = source_fields.get(field_name)
            value = row.get(source_name) if source_name is not None else None
            value = _optional_text(value, field_name)

            # 缺失或空白时使用默认值。没配置默认值表示必填。
            if value is None:
                if "default" not in rule:
                    raise YcRequestsError(
                        "yc_invalid_response",
                        f"元仓仓库记录缺少必填字段 {field_name}。",
                    )
                value = rule["default"]

            warehouse[field_name] = value

        warehouses.append(warehouse)

    return warehouses

def _optional_text(value, field_name: str) -> str | None:
    """
    清理可选文本，缺失或只有空白时返回 None
    Args:
        value:
        field_name:

    Returns:

    """
    if value is None:
        return None
    if not isinstance(value, str):
        raise YcRequestsError(
            "yc_invalid_response", f"元仓返回的{field_name}格式不正确。"
        )
    return value.strip() or None
