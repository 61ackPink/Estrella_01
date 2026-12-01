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

from apps.inventory.api.serializers.stock import StockQuerySerializer, WarehouseStockQuerySerializer
from apps.inventory.services.live_stock_service import read_warehouse_stock, read_warehouse_stock_page
from apps.overseas_warehouse.api.errors import connection_request_error_status
from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.rbac.permissions import HasRBACPermission
from common.api.responses import CustomResponse


logger = logging.getLogger(__name__)
STOCK_ERROR_STATUSES = {
    "warehouse_inactive": status.HTTP_400_BAD_REQUEST,
    "warehouse_not_available": status.HTTP_400_BAD_REQUEST,
    "stock_page_out_of_range": status.HTTP_404_NOT_FOUND,
    "stock_total_changed": status.HTTP_409_CONFLICT,
    "stock_full_limit_exceeded": status.HTTP_422_UNPROCESSABLE_ENTITY,
}


class StockView(APIView):
    """授权用户可按连接和仓库读取指定页。"""

    permission_classes = [IsAuthenticated, HasRBACPermission]
    permission_map = {"GET": "inventory.view"}
    query_serializer_class = StockQuerySerializer
    read_stock = staticmethod(read_warehouse_stock_page)

    def get(self, request):
        """校验查询参数，库存读取成功才返回数据，失败统一返回可读错误。"""
        serializer = self.query_serializer_class(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        try:
            stock = self.read_stock(**serializer.validated_data)
        except ConnectionServiceError as exc:
            response_status = STOCK_ERROR_STATUSES.get(exc.code) or connection_request_error_status(exc.code)
            return CustomResponse(
                data={"code": exc.code, "message": str(exc)}, message=str(exc), status=response_status,
            )
        except Exception:
            # 运行日志只记连接编号，避免记录请求原文或供应商响应。
            logger.error("读取库存失败 connection_id=%s", serializer.validated_data["connection_id"])
            message = "库存读取失败，请稍后重试。"
            return CustomResponse(
                data={"code": "stock_read_failed", "message": message},
                message=message, status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        return CustomResponse(data=stock, message="实时库存读取成功。")


class WarehouseStockView(StockView):
    """沿用库存查看权限，一次返回所选仓库的完整库存。"""

    query_serializer_class = WarehouseStockQuerySerializer
    read_stock = staticmethod(read_warehouse_stock)
