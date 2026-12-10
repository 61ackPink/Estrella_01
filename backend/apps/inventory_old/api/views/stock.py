"""
-*- coding: utf-8 -*-
@File  : stock.py
@Author: 61ackPink
@Time  : 2026/12/01
@Desc  : 提供只读单仓库存分页和整仓读取接口
"""

import logging

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.inventory_old.api.serializers.stock import StockPageQuerySerializer, WarehouseStockQuerySerializer
from apps.inventory_old.services.live_stock_service import read_all_warehouse_stock, read_warehouse_stock_page
from apps.overseas_warehouse.api.errors import connection_request_error_status
from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.rbac.permissions import HasRBACPermission
from common.api.responses import CustomResponse


logger = logging.getLogger(__name__)
STOCK_ERROR_STATUSES = {
    "warehouse_inactive": status.HTTP_400_BAD_REQUEST,
    "warehouse_not_available": status.HTTP_400_BAD_REQUEST,
    "stock_page_out_of_range": status.HTTP_404_NOT_FOUND,
    "bundle_not_found": status.HTTP_404_NOT_FOUND,
    "stock_total_changed": status.HTTP_409_CONFLICT,
    "stock_full_limit_exceeded": status.HTTP_422_UNPROCESSABLE_ENTITY,
}


class StockReadView(APIView):
    """库存和组合查询共用库存查看权限与错误响应。"""

    permission_classes = [IsAuthenticated, HasRBACPermission]
    permission_map = {"GET": "inventory.view"}

    def stock_error_response(self, error, connection_id):
        """把库存读取失败转成前端可显示的错误。"""
        if isinstance(error, ConnectionServiceError):
            response_status = STOCK_ERROR_STATUSES.get(error.code) or connection_request_error_status(error.code)
            return CustomResponse(
                data={"code": error.code, "message": str(error)}, message=str(error), status=response_status,
            )
        # 意外异常可能带有元仓请求原文或响应，日志只记连接编号。
        logger.error("读取库存失败 connection_id=%s", connection_id)
        message = "库存读取失败，请稍后重试。"
        return CustomResponse(
            data={"code": "stock_read_failed", "message": message}, message=message,
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


class StockPageView(StockReadView):
    """读取选中仓库的指定页。"""

    def get(self, request):
        """校验仓库和页码参数，直接请求该页库存。"""
        serializer = StockPageQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        query = serializer.validated_data
        try:
            stock = read_warehouse_stock_page(**query)
        except Exception as error:
            return self.stock_error_response(error, query["connection_id"])
        return CustomResponse(data=stock, message="实时库存读取成功。")


class FullWarehouseStockView(StockReadView):
    """一次返回所选仓库的全部库存。"""

    def get(self, request):
        """校验仓库参数，等整仓数据读齐后再返回。"""
        serializer = WarehouseStockQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        query = serializer.validated_data
        try:
            stock = read_all_warehouse_stock(**query)
        except Exception as error:
            return self.stock_error_response(error, query["connection_id"])
        return CustomResponse(data=stock, message="实时库存读取成功。")
