"""
-*- coding: utf-8 -*-
@File  : warehouse.py
@Author: 61ackPink
@Time : 2026/12/8
@Desc : 查看本地仓库清单和设置仓库启停状态
"""

import logging

from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.parsers import JSONParser

from apps.audit.services import build_audit_context
from apps.integrations.models import IntegrationConnection
from apps.rbac.api.base import RBACAPIView
from apps.warehouse.api.serializers.warehouse import (
    WarehouseInfoSerializer,
    WarehouseStatusSerializer,
)
from apps.warehouse.models.warehouse import Warehouse
from apps.warehouse.services.status_service import DefaultWarehouseDisableError, change_warehouse_status
from common.api.pagination import StandardPageNumberPagination
from common.api.responses import CustomResponse


logger = logging.getLogger(__name__)


class WarehouseListView(RBACAPIView):
    """
    查看一条第三方连接下已保存的仓库清单。
    """

    permission_map = {"GET": "warehouse.catalog.view"}

    def get(self, request, connection_id: int):
        """
        分页返回指定连接的仓库，包含启用和停用的仓库。
        """
        # 1. 确认连接存在，区分无效连接和空清单。
        get_object_or_404(
            IntegrationConnection.objects.only("id"),
            pk=connection_id,
        )

        # 2. 查询这条连接下的本地仓库，按仓库编码排序。
        warehouses = Warehouse.objects.filter(connection_id=connection_id).only(
            "id", "warehouse_code", "name", "site_code", "is_enabled",
        ).order_by("warehouse_code", "id")

        # 3. 分页并返回公开字段。
        paginator = StandardPageNumberPagination()
        page = paginator.paginate_queryset(warehouses, request, view=self)
        serializer = WarehouseInfoSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)


class WarehouseStatusView(RBACAPIView):
    """修改指定连接下仓库的启停状态。"""

    permission_map = {"PATCH": "warehouse.catalog.change_status"}
    parser_classes = [JSONParser]
    audit_target_type = "warehouse"
    audit_target_kwarg = "warehouse_id"

    def patch(self, request, connection_id: int, warehouse_id: int):
        """校验启停状态，保存后返回仓库公开信息。"""
        serializer = WarehouseStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            warehouse = change_warehouse_status(
                connection_id=connection_id,
                warehouse_id=warehouse_id,
                is_enabled=serializer.validated_data["is_enabled"],
                operator=request.user,
                audit_context=build_audit_context(request),
            )
        except (IntegrationConnection.DoesNotExist, Warehouse.DoesNotExist):
            raise NotFound("该连接下没有这个仓库。") from None
        except DefaultWarehouseDisableError as exc:
            return CustomResponse(
                message=str(exc),
                status=status.HTTP_409_CONFLICT,
            )
        except Exception:
            logger.error("修改仓库启停状态失败，连接 ID=%s，仓库 ID=%s", connection_id, warehouse_id)
            return CustomResponse(
                message="仓库启停状态修改失败，请稍后重试。",
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        return CustomResponse(
            data=WarehouseInfoSerializer(warehouse).data,
            message="仓库启停状态已保存。",
        )
