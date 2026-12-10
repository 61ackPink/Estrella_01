"""
-*- coding: utf-8 -*-
@File  : defaults.py
@Author: 61ackPink
@Time : 2026/12/8
@Desc : 默认仓库查询和修改接口
"""

import logging

from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.parsers import JSONParser

from apps.audit.services import build_audit_context
from apps.integrations.models import IntegrationConnection
from apps.rbac.api.base import RBACAPIView
from apps.warehouse.api.serializers.defaults import WarehouseDefaultInfoSerializer, WarehouseDefaultSerializer
from apps.warehouse.models import Warehouse
from apps.warehouse.services.defaults_service import (
    DefaultWarehouseUnavailableError,
    get_warehouse_default,
    save_warehouse_default,
)
from common.api.responses import CustomResponse


logger = logging.getLogger(__name__)


class WarehouseDefaultView(RBACAPIView):
    """查看和修改一条连接的默认仓库。"""

    permission_map = {
        "GET": "warehouse.catalog.view",
        "PATCH": "warehouse.defaults.change",
    }
    parser_classes = [JSONParser]
    audit_target_type = "integration_connection"
    audit_target_kwarg = "connection_id"

    def get(self, request, connection_id: int):
        """返回已选仓库，未设置时返回 null。"""
        try:
            warehouse = get_warehouse_default(connection_id)
        except IntegrationConnection.DoesNotExist:
            raise NotFound("第三方连接不存在。") from None

        return CustomResponse(data=WarehouseDefaultInfoSerializer({"default_warehouse": warehouse}).data)

    def patch(self, request, connection_id: int):
        """按仓库 ID 设置默认仓库，传 null 时清除。"""
        serializer = WarehouseDefaultSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            warehouse = save_warehouse_default(
                connection_id=connection_id,
                default_warehouse_id=serializer.validated_data["default_warehouse_id"],
                operator=request.user,
                audit_context=build_audit_context(request),
            )
        except IntegrationConnection.DoesNotExist:
            raise NotFound("第三方连接不存在。") from None
        except Warehouse.DoesNotExist:
            raise NotFound("该连接下没有这个仓库。") from None
        except DefaultWarehouseUnavailableError as exc:
            raise ValidationError({"default_warehouse_id": str(exc)}) from None
        except Exception:
            logger.error("修改默认仓库失败，连接 ID=%s", connection_id)
            return CustomResponse(
                message="默认仓库保存失败，请稍后重试。",
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        return CustomResponse(
            data=WarehouseDefaultInfoSerializer({"default_warehouse": warehouse}).data,
            message="默认仓库设置已保存。",
        )
