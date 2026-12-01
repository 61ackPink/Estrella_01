"""
-*- coding: utf-8 -*-
@File  : stock.py
@Author: 61ackPink
@Time  : 2026/12/01
@Desc  : 提供只读单仓库存分页接口
"""

import logging

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.inventory.api.serializers.stock import StockQuerySerializer
from apps.inventory.services.live_stock_service import read_warehouse_stock_page
from apps.overseas_warehouse.api.errors import connection_request_error_status
from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.rbac.permissions import HasRBACPermission
from common.api.responses import CustomResponse


logger = logging.getLogger(__name__)


class StockView(APIView):
    """授权用户可按连接和仓库读取当前库存。"""

    permission_classes = [IsAuthenticated, HasRBACPermission]
    permission_map = {"GET": "inventory.view"}

    def get(self, request):
        """校验仓库选择，并返回实时分页数据或安全错误。"""
        serializer = StockQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        try:
            stock = read_warehouse_stock_page(**serializer.validated_data)
        except ConnectionServiceError as exc:
            if exc.code == "stock_page_out_of_range":
                response_status = status.HTTP_404_NOT_FOUND
            elif exc.code in ("warehouse_inactive", "warehouse_not_available"):
                response_status = status.HTTP_400_BAD_REQUEST
            else:
                response_status = connection_request_error_status(exc.code)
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
