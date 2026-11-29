"""
-*- coding: utf-8 -*-
@File  : registry.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 按 ERP 类型选择对应的连接代码
"""

from apps.overseas_warehouse.providers.contracts.errors import ERPConnectionError
from apps.overseas_warehouse.providers.yc import YuanCangAdapter


ADAPTERS = {"yuancang": YuanCangAdapter}


def get_adapter(adapter_code: str, credential_profile: str):
    """调用方只传服务商代码和账号配置名。这里不需要读取库存表。"""
    adapter_class = ADAPTERS.get(adapter_code)
    if adapter_class is None:
        raise ERPConnectionError("erp_adapter_unavailable", "该 ERP 类型尚未接入。", status_code=503)
    return adapter_class(credential_profile)
