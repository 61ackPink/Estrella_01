"""
-*- coding: utf-8 -*-
@File  : bundle_stock.py
@Author: 61ackPink
@Time  : 2026/12/02
@Desc  : 按连接和仓库读取组合列表及可组套数
"""

from apps.inventory_old.api.serializers.stock import BundleDetailQuerySerializer, StockPageQuerySerializer
from apps.inventory_old.api.views.stock import StockReadView
from apps.inventory_old.services.bundle_stock_service import read_bundle_stock_detail, read_bundle_stock_list
from common.api.responses import CustomResponse


class BundleStockReadView(StockReadView):
    """组合列表和详情共用「查看组合」，角色可以单独获得这项权限。"""

    permission_map = {"GET": "inventory_bundles.view"}


class BundleStockListView(BundleStockReadView):
    """一次返回当前页组合的可组套数。"""

    def get(self, request):
        """
        校验选仓和分页参数，再读取当前页的组合。

        Args:
            request: 查询参数包含连接 ID、仓库编码、页码和每页条数。

        Returns:
            当前页组合、可组套数和分页信息。查询失败时返回统一错误。
        """
        serializer = StockPageQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        query = serializer.validated_data

        try:
            result = read_bundle_stock_list(**query)
        except Exception as error:
            return self.stock_error_response(error, query["connection_id"])

        return CustomResponse(data=result, message="组合库存读取成功。")


class BundleStockDetailView(BundleStockReadView):
    """打开一条组合及其子件库存。"""

    def get(self, request):
        """校验连接、仓库和本地组合 ID，再读取组合详情。"""
        serializer = BundleDetailQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        query = serializer.validated_data

        try:
            result = read_bundle_stock_detail(**query)
        except Exception as error:
            return self.stock_error_response(error, query["connection_id"])

        return CustomResponse(data=result, message="组合详情读取成功。")
