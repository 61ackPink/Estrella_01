"""
-*- coding: utf-8 -*-
@File  : connection_warehouses.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 读取所选账号开通的全部仓库
"""

import logging

from rest_framework import status

from apps.overseas_warehouse.api.errors import connection_request_error_status
from apps.overseas_warehouse.api.views.connection import ConnectionView
from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.services.warehouse_query_service import list_connection_warehouses
from common.api.responses import CustomResponse


logger = logging.getLogger(__name__)


class ConnectionWarehousesView(ConnectionView):
    """给连接管理员返回该账号在元仓开通的全部仓库。"""

    permission_map = {"GET": "overseas_warehouse.manage_connections"}

    def get(self, request, connection_id):
        """返回路径指定账号的实时仓库清单，供页面浏览和选仓。"""
        try:
            warehouses = list_connection_warehouses(connection_id)
        except ConnectionServiceError as exc:
            return CustomResponse(
                data={"code": exc.code, "message": str(exc)},
                message=str(exc),
                status=connection_request_error_status(exc.code),
            )
        except Exception:
            # 查询异常可能带请求上下文，只记录编号，浏览器只收到固定提示。
            logger.error("读取海外仓仓库失败 connection_id=%s", connection_id)
            message = "仓库清单读取失败，请稍后重试。"
            return CustomResponse(
                data={"code": "warehouse_list_failed", "message": message},
                message=message,
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        return CustomResponse(data={"warehouses": warehouses}, message="仓库清单读取成功。")
