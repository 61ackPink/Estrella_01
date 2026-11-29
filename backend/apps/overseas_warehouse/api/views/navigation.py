"""
-*- coding: utf-8 -*-
@File  : navigation.py
@Author: 61ackPink
@Time  : 2026/11/29
@Desc  : 提供服务商、站点和仓库逐级选项
"""

from apps.overseas_warehouse.api.serializers.stock_source import StockNavigationQuerySerializer
from apps.overseas_warehouse.api.views.configuration import ConfigurationView
from apps.overseas_warehouse.services.stock_navigation import stock_navigation_options
from common.api.responses import CustomResponse


class StockNavigationView(ConfigurationView):
    permission_map = {"GET": "inventory.view"}

    def get(self, request):
        query = StockNavigationQuerySerializer(data=request.query_params.dict())
        query.is_valid(raise_exception=True)
        return CustomResponse(
            data=stock_navigation_options(**query.validated_data),
            message="获取库存查询选项成功。",
        )
