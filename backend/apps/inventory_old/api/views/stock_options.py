"""
-*- coding: utf-8 -*-
@File  : stock_options.py
@Author: 61ackPink
@Time  : 2026/12/01
@Desc  : 提供库存页的账号和仓库选项
"""

import logging

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.inventory_old.services.stock_options_service import list_stock_connections, list_stock_warehouses
from apps.overseas_warehouse.api.errors import connection_request_error_status
from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.rbac.permissions import HasRBACPermission
from common.api.responses import CustomResponse


logger = logging.getLogger(__name__)


class StockOptionsView(APIView):
    """库存查询和组合查询共用账号、仓库选项。"""

    permission_classes = [IsAuthenticated, HasRBACPermission]
    # 两个页面都得先选仓，能看其中任一页面就可以读取选项。
    permission_map = {"GET": ("inventory.view", "inventory_bundles.view")}


class StockConnectionOptionsView(StockOptionsView):
    """读取已启用的账号以及当前可用的默认账号。"""

    def get(self, request):
        """给库存页一次返回本地账号选项和有效默认连接。"""
        return CustomResponse(data=list_stock_connections(), message="库存账号选项读取成功。")


class StockWarehouseOptionsView(StockOptionsView):
    """读取一个账号开通且已启用的仓库。"""

    def get(self, request, connection_id):
        """读取本地仓库清单，返回可选仓和有效默认值。"""
        try:
            result = list_stock_warehouses(connection_id)
        except ConnectionServiceError as exc:
            return CustomResponse(
                data={"code": exc.code, "message": str(exc)}, message=str(exc),
                status=connection_request_error_status(exc.code),
            )
        except Exception:
            # 底层异常可能包含第三方请求信息，日志只保留连接编号。
            logger.error("读取库存仓库选项失败 connection_id=%s", connection_id)
            message = "库存仓库选项读取失败，请稍后重试。"
            return CustomResponse(
                data={"code": "stock_warehouse_options_failed", "message": message},
                message=message, status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        return CustomResponse(data=result, message="库存仓库选项读取成功。")
