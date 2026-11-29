"""
-*- coding: utf-8 -*-
@File  : site.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 提供国家站点配置接口
"""

from apps.overseas_warehouse.api.serializers.configuration import (
    SiteCreateSerializer,
    SiteInfoSerializer,
    SiteQuerySerializer,
    SiteUpdateSerializer,
)
from apps.overseas_warehouse.api.views.configuration import (
    ConfigurationDetailView,
    ConfigurationListView,
)
from apps.overseas_warehouse.models import InventorySite



class SiteListView(ConfigurationListView):
    model = InventorySite
    info_serializer = SiteInfoSerializer
    query_serializer = SiteQuerySerializer
    create_serializer = SiteCreateSerializer
    label = "海外仓站点"
    audit_target_type = "inventory_site"
    duplicate_message = "该服务商下的站点编码已存在。"


class SiteDetailView(ConfigurationDetailView):
    model = InventorySite
    info_serializer = SiteInfoSerializer
    update_serializer = SiteUpdateSerializer
    label = "海外仓站点"
    audit_target_type = "inventory_site"
