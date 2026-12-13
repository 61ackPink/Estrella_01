"""
-*- coding: utf-8 -*-
@File  : stock.py
@Desc  : 查询新版整仓库存
"""

import logging

from django.core.exceptions import ValidationError
from rest_framework import status

from apps.integrations.services.credential_crypto import CredentialCryptoError
from apps.integrations.warehouse.error import StockQueryError
from apps.inventory.api.serializers.stock import StockQuerySerializer
from apps.inventory.services.stock_service import get_warehouse_stock
from apps.rbac.api.base import RBACAPIView
from common.api.responses import CustomResponse


logger = logging.getLogger(__name__)

STOCK_QUERY_ERRORS = {
    "stock_query_timeout": (status.HTTP_504_GATEWAY_TIMEOUT, "服务商库存查询超时，请稍后重试。"),
    "stock_total_changed": (status.HTTP_409_CONFLICT, "读取期间库存明细总数已变化，请重新查询。"),
    "stock_query_failed": (status.HTTP_502_BAD_GATEWAY, "服务商库存查询失败，请稍后重试。"),
}


class StockView(RBACAPIView):
    """读取指定仓库的全部库存，供前端本地搜索。"""

    permission_map = {
        "GET": "inventory.stock.view"
    }

    def get(self, request):
        # 1. 校验连接 ID 和本地仓库 ID。
        serializer = StockQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        query = serializer.validated_data

        # 2. 查询整仓库存并处理查询失败的情况。
        try:
            stock = get_warehouse_stock(**query)
        except ValidationError as exc:
            connection_errors = getattr(exc, "error_dict", {}).get("connection_id", [])
            code = connection_errors[0].code if connection_errors else getattr(exc, "code", None)
            response_status = status.HTTP_400_BAD_REQUEST
            if code in {"warehouse_not_available", "connection_not_found"}:
                response_status = status.HTTP_404_NOT_FOUND
            return CustomResponse(data={"code": code}, message=exc.messages[0], status=response_status)
        except StockQueryError as exc:
            response_status, message = STOCK_QUERY_ERRORS.get(exc.code, STOCK_QUERY_ERRORS["stock_query_failed"])
            return CustomResponse(data={"code": exc.code}, message=message, status=response_status)
        except CredentialCryptoError:
            return CustomResponse(
                message="暂时无法读取连接凭据，请联系管理员。",
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        except Exception:
            logger.error("读取库存失败，连接 ID=%s，仓库 ID=%s", query["connection_id"], query["warehouse_id"])
            return CustomResponse(message="库存读取失败，请稍后重试。", status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        # 3. 一次返回整仓明细。
        return CustomResponse(data=stock, message="实时库存读取成功。")
