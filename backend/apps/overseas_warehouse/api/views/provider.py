"""
-*- coding: utf-8 -*-
@File  : provider.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 提供海外仓服务商配置接口
"""

from apps.overseas_warehouse.api.serializers.configuration import (
    ProviderCreateSerializer,
    ProviderInfoSerializer,
    ProviderQuerySerializer,
    ProviderUpdateSerializer,
)
from apps.overseas_warehouse.api.views.configuration import (
    ConfigurationDetailView,
    ConfigurationListView,
)
from apps.overseas_warehouse.models import InventoryProvider



class ProviderListView(ConfigurationListView):
    model = InventoryProvider
    info_serializer = ProviderInfoSerializer
    query_serializer = ProviderQuerySerializer
    create_serializer = ProviderCreateSerializer
    label = "海外仓服务商"
    audit_target_type = "inventory_provider"
    duplicate_message = "服务商编码已存在。"


class ProviderDetailView(ConfigurationDetailView):
    model = InventoryProvider
    info_serializer = ProviderInfoSerializer
    update_serializer = ProviderUpdateSerializer
    label = "海外仓服务商"
    audit_target_type = "inventory_provider"
