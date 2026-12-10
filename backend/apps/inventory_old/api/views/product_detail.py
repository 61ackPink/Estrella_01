"""
-*- coding: utf-8 -*-
@File  : product_detail.py
@Author: 61ackPink
@Time  : 2026/12/02
@Desc  : 提供库存行的 ERP 商品详情接口
"""

import logging

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.inventory_old.api.serializers.product_detail import ProductDetailQuerySerializer
from apps.inventory_old.services.product_detail_service import read_inventory_product_detail
from apps.overseas_warehouse.api.errors import connection_request_error_status
from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.rbac.permissions import HasRBACPermission
from common.api.responses import CustomResponse


logger = logging.getLogger(__name__)


class InventoryProductDetailView(APIView):
    """库存查看用户可以打开商品详情，沿用库存页的查看权限。"""

    permission_classes = [IsAuthenticated, HasRBACPermission]
    permission_map = {"GET": "inventory.view"}

    def get(self, request, connection_id):
        """校验客户 SKU，读取该连接下的 ERP 商品资料。"""
        serializer = ProductDetailQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        try:
            product = read_inventory_product_detail(connection_id, **serializer.validated_data)
        except ConnectionServiceError as error:
            response_status = (
                status.HTTP_404_NOT_FOUND
                if error.code == "product_not_found"
                else connection_request_error_status(error.code)
            )
            return CustomResponse(
                data={"code": error.code, "message": str(error)}, message=str(error), status=response_status,
            )
        except Exception:
            # 只记连接编号，避免把凭据、上游响应或商品资料写进日志。
            logger.error("读取 ERP 商品详情失败 connection_id=%s", connection_id)
            message = "商品详情读取失败，请稍后重试。"
            return CustomResponse(
                data={"code": "product_detail_failed", "message": message}, message=message,
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        return CustomResponse(data=product, message="ERP 商品详情读取成功。")
