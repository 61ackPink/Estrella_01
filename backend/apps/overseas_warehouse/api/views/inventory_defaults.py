"""
-*- coding: utf-8 -*-
@File  : inventory_defaults.py
@Author: 61ackPink
@Time  : 2026/12/01
@Desc  : 按权限提供库存页默认配置的读取和保存
"""

import logging

from rest_framework import status
from rest_framework.exceptions import ParseError, UnsupportedMediaType

from apps.audit.services import build_audit_context
from apps.overseas_warehouse.api.errors import connection_request_error_status
from apps.overseas_warehouse.api.serializers.inventory_defaults import (
    ConnectionDefaultsSerializer,
    InventoryDefaultsSerializer,
)
from apps.overseas_warehouse.api.views.connection import ConnectionView
from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.services.inventory_defaults_service import (
    read_connection_defaults,
    read_inventory_defaults,
    save_connection_defaults,
    save_inventory_defaults,
)
from common.api.responses import CustomResponse


logger = logging.getLogger(__name__)


class DefaultsView(ConnectionView):
    """默认配置跟连接管理用同一套查看和修改权限。"""

    permission_map = {
        "GET": "overseas_warehouse.view",
        "PATCH": "overseas_warehouse.manage_connections",
    }

    def read_defaults(self, reader, **route_params):
        """按当前请求范围读取已保存的普通配置。"""
        try:
            result = reader(**route_params)
        except ConnectionServiceError as exc:
            return _business_error(exc)
        return CustomResponse(data=result, message="获取库存默认配置成功。")

    def save_defaults(self, request, serializer_class, saver, **route_params):
        """校验 JSON，保存本次默认选择，并将失败换成安全提示。"""
        try:
            serializer = serializer_class(data=request.data)
        except ParseError:
            return _error("inventory_defaults_invalid_json", "请求内容格式不正确。", status.HTTP_400_BAD_REQUEST)
        except UnsupportedMediaType:
            return _error(
                "inventory_defaults_unsupported_media", "请求内容须使用 JSON。", status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            )
        if not serializer.is_valid():
            return CustomResponse(
                data=serializer.errors, message="库存默认配置校验失败。", status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            result = saver(
                operator=request.user, audit_context=build_audit_context(request),
                **route_params, **serializer.validated_data,
            )
        except ConnectionServiceError as exc:
            return _business_error(exc)
        except Exception:
            # 默认地区校验会请求 ERP，避免把底层异常和请求资料直接输出。
            logger.error("保存库存默认配置失败 connection_id=%s", route_params.get("connection_id"))
            return _error(
                "inventory_defaults_save_failed", "库存默认配置保存失败，请稍后重试。",
                status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        return CustomResponse(data=result, message="库存默认配置已保存。")


class InventoryDefaultsView(DefaultsView):
    """读取或修改平台共享的默认服务商账号。"""

    def get(self, request):
        """读取默认连接编号以及它当前是否启用。"""
        return self.read_defaults(read_inventory_defaults)

    def patch(self, request):
        """保存或清除默认连接编号。"""
        return self.save_defaults(request, InventoryDefaultsSerializer, save_inventory_defaults)


class ConnectionInventoryDefaultsView(DefaultsView):
    """读取或修改指定连接的默认地区与仓库。"""

    def get(self, request, connection_id):
        """读取该连接保存的默认地区和仓库。"""
        return self.read_defaults(read_connection_defaults, connection_id=connection_id)

    def patch(self, request, connection_id):
        """核对这条连接下的仓库后，保存成组的默认值。"""
        return self.save_defaults(
            request, ConnectionDefaultsSerializer, save_connection_defaults, connection_id=connection_id,
        )


def _business_error(exc):
    """让默认值校验失败返回 400，连接和上游故障沿用现有错误状态。"""
    response_status = (
        status.HTTP_400_BAD_REQUEST if exc.code.startswith("default_")
        else connection_request_error_status(exc.code)
    )
    return _error(exc.code, str(exc), response_status)


def _error(code, message, response_status):
    """返回统一错误结构，前端可以通过编码区分具体原因。"""
    return CustomResponse(data={"code": code, "message": message}, message=message, status=response_status)
