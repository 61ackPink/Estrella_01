"""
-*- coding: utf-8 -*-
@File  : warehouse_binding.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 按连接查看和保存仓库绑定
"""

import logging

from rest_framework import status
from rest_framework.exceptions import ParseError, UnsupportedMediaType

from apps.audit.models import OperationLog
from apps.audit.services import build_audit_context, create_operation_log
from apps.overseas_warehouse.api.errors import connection_request_error_status
from apps.overseas_warehouse.api.serializers.warehouse_binding import (
    WarehouseBindingCreateSerializer,
    WarehouseBindingInfoSerializer,
)
from apps.overseas_warehouse.api.views.connection import ConnectionView
from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.models import OverseasWarehouseBinding, OverseasWarehouseConnection
from apps.overseas_warehouse.services.warehouse_binding_service import bind_warehouse
from common.api.pagination import StandardPageNumberPagination
from common.api.responses import CustomResponse


logger = logging.getLogger(__name__)


class WarehouseBindingListCreateView(ConnectionView):
    """给管理员查看本地绑定，并把选中的仓库保存到指定连接。"""

    permission_map = {
        "GET": "overseas_warehouse.manage_connections",
        "POST": "overseas_warehouse.manage_connections",
    }

    def get(self, request, connection_id):
        """分页读取本地绑定。连接停用时仍允许查看，方便定位以前绑过哪些仓。"""
        if not OverseasWarehouseConnection.objects.filter(pk=connection_id).exists():
            message = "海外仓连接不存在。"
            return CustomResponse(
                data={"code": "connection_not_found", "message": message},
                message=message,
                status=status.HTTP_404_NOT_FOUND,
            )
        paginator = StandardPageNumberPagination()
        bindings = OverseasWarehouseBinding.objects.filter(connection_id=connection_id)
        page = paginator.paginate_queryset(bindings, request, view=self)
        return paginator.get_paginated_response(WarehouseBindingInfoSerializer(page, many=True).data)

    def post(self, request, connection_id):
        """校验仓库编码并保存绑定，返回记录或可读的失败原因。"""
        audit_context = build_audit_context(request)
        try:
            serializer = WarehouseBindingCreateSerializer(data=request.data)
        except ParseError:
            return self._binding_failed(
                request, connection_id, audit_context,
                "warehouse_binding_invalid_json", "请求内容格式不正确。", status.HTTP_400_BAD_REQUEST,
            )
        except UnsupportedMediaType:
            return self._binding_failed(
                request, connection_id, audit_context,
                "warehouse_binding_unsupported_media", "请求内容须使用 JSON。", status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            )
        if not serializer.is_valid():
            return self._binding_failed(
                request, connection_id, audit_context,
                "warehouse_binding_invalid_input", "仓库绑定数据校验失败。", status.HTTP_400_BAD_REQUEST,
                errors=serializer.errors,
            )
        try:
            binding = bind_warehouse(
                connection_id=connection_id, operator=request.user,
                audit_context=audit_context, **serializer.validated_data,
            )
        except ConnectionServiceError as exc:
            response_status = {
                "warehouse_not_available": status.HTTP_400_BAD_REQUEST,
                "warehouse_already_bound": status.HTTP_409_CONFLICT,
            }.get(exc.code, connection_request_error_status(exc.code))
            return self._binding_failed(
                request, connection_id, audit_context, exc.code, str(exc), response_status,
            )
        except Exception:
            logger.error("保存海外仓绑定失败 connection_id=%s", connection_id)
            return self._binding_failed(
                request, connection_id, audit_context, "warehouse_binding_failed",
                "仓库绑定保存失败，请稍后重试。", status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        return CustomResponse(
            data=WarehouseBindingInfoSerializer(binding).data,
            message="仓库已绑定。",
            status=status.HTTP_201_CREATED,
        )

    def _binding_failed(self, request, connection_id, audit_context, code, message, response_status, *, errors=None):
        """绑定没成功时记录连接编号和固定错误，避免把请求内容写进日志。"""
        try:
            create_operation_log(
                operator=request.user, module="overseas_warehouse",
                action="overseas_warehouse_bindings.create", action_name="绑定海外仓仓库",
                target_type=self.audit_target_type, target_id=connection_id,
                result=OperationLog.Result.FAILED, failure_code=code, failure_message=message,
                audit_context=audit_context,
            )
        except Exception:
            logger.warning("仓库绑定失败日志写入失败 connection_id=%s", connection_id)
        return CustomResponse(
            data=errors if errors is not None else {"code": code, "message": message},
            message=message,
            status=response_status,
        )
