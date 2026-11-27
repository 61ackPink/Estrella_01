"""
-*- coding: utf-8 -*-
@File  : registry.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 按 ERP 类型选择对应的连接代码
"""

from apps.inventory.erp.errors import ERPConnectionError
from apps.inventory.erp.yuancang import YuanCangAdapter
from apps.inventory.models import InventoryConnection


ADAPTERS = {InventoryConnection.Adapter.YUANCANG: YuanCangAdapter}


def get_adapter(connection):
    """接入新 ERP 时，在这里登记它自己的处理类。"""
    adapter_class = ADAPTERS.get(connection.adapter)
    if adapter_class is None:
        raise ERPConnectionError("erp_adapter_unavailable", "该 ERP 类型尚未接入。", status_code=503)
    return adapter_class(connection.credential_profile)
