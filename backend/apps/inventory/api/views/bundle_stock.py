"""
-*- coding: utf-8 -*-
@File  : bundle_stock.py
@Author: 61ackPink
@Time : 2026/12/12 20:47
@Desc : 查询指定仓库的组合库存，返回各组合的可组套数
"""

import logging

from django.core.exceptions import ValidationError
from rest_framework import status

from apps.integrations.services.credential_crypto import CredentialCryptoError
from apps.integrations.warehouse.error import StockQueryError
from apps.inventory.api.serializers.stock import StockQuerySerializer
from apps.inventory.api.views.stock import STOCK_QUERY_ERRORS
from apps.inventory.services.bundle_stock_service import get_warehouse_bundle_stock
from apps.rbac.api.base import RBACAPIView
from common.api.responses import CustomResponse


logger = logging.getLogger(__name__)


class BundleStockView(RBACAPIView):
    """查询指定仓库的全部组合库存。"""

    permission_map = {"GET": "inventory.bundles.view"}

    def get(self, request):
        # 1. 校验查询参数，取得连接 ID 和本地仓库 ID。
        serializer = StockQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        query = serializer.validated_data

        # 2. 读取本地组合关系，结合所选仓库的实时库存计算可组套数。
        try:
            bundle_stock = get_warehouse_bundle_stock(**query)
        except ValidationError as exc:
            connection_errors = getattr(exc, "error_dict", {}).get("connection_id", ())
            code = connection_errors[0].code if connection_errors else getattr(exc, "code", None)

            response_status = status.HTTP_400_BAD_REQUEST
            if code in {"warehouse_not_available", "connection_not_found"}:
                response_status = status.HTTP_404_NOT_FOUND

            return CustomResponse(
                data={"code": code},
                message=exc.messages[0],
                status=response_status,
            )
        except StockQueryError as exc:
            response_status, message = STOCK_QUERY_ERRORS.get(
                exc.code, STOCK_QUERY_ERRORS["stock_query_failed"],
            )
            return CustomResponse(
                data={"code": exc.code},
                message=message,
                status=response_status,
            )
        except CredentialCryptoError:
            return CustomResponse(
                message="暂时无法读取连接凭据，请联系管理员。",
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        except Exception:
            logger.error(
                "读取组合库存失败，连接 ID=%s，仓库 ID=%s",
                query["connection_id"],
                query["warehouse_id"],
            )
            return CustomResponse(
                message="组合库存读取失败，请稍后重试。",
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        # 3. 一次返回所选仓库的组合库存列表，供前端搜索。
        return CustomResponse(data=bundle_stock, message="组合库存读取成功。")