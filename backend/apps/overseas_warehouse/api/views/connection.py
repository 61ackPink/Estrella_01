"""
-*- coding: utf-8 -*-
@File  : connection.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 提供 ERP 连接配置和连接测试接口
"""

from django.shortcuts import get_object_or_404
from rest_framework.exceptions import ValidationError

from apps.audit.models import OperationLog
from apps.audit.services import build_audit_context, create_operation_log
from apps.overseas_warehouse.api.serializers.configuration import (
    ConnectionCreateSerializer,
    ConnectionInfoSerializer,
    ConnectionQuerySerializer,
    ConnectionUpdateSerializer,
)
from apps.overseas_warehouse.api.serializers.warehouse_sync import WarehouseSyncConfirmSerializer, WarehouseSyncPreviewSerializer
from apps.overseas_warehouse.api.views.configuration import (
    ConfigurationDetailView,
    ConfigurationListView,
    ConfigurationView,
)
from apps.overseas_warehouse.providers.contracts.errors import ERPConnectionError
from apps.overseas_warehouse.models import InventoryConnection
from apps.overseas_warehouse.services.connection import check_erp_connection
from apps.overseas_warehouse.services.warehouse_sync import confirm_warehouse_sync, preview_warehouse_sync
from common.api.responses import CustomResponse



class ConnectionListView(ConfigurationListView):
    permission_map = {"GET": "inventory_settings.view", "POST": "inventory.manage_connections"}
    model = InventoryConnection
    info_serializer = ConnectionInfoSerializer
    query_serializer = ConnectionQuerySerializer
    create_serializer = ConnectionCreateSerializer
    label = "海外仓连接"
    audit_target_type = "inventory_connection"
    duplicate_message = "该服务商下的连接编码已存在。"


class ConnectionDetailView(ConfigurationDetailView):
    permission_map = {"GET": "inventory_settings.view", "PATCH": "inventory.manage_connections"}
    model = InventoryConnection
    info_serializer = ConnectionInfoSerializer
    update_serializer = ConnectionUpdateSerializer
    label = "海外仓连接"
    audit_target_type = "inventory_connection"


class ConnectionTestView(ConfigurationView):
    permission_map = {"POST": "inventory.test_connections"}
    audit_target_type = "inventory_connection"

    def post(self, request, object_id):
        if request.data:
            raise ValidationError({"non_field_errors": ["连接测试无需提交参数。"]})
        connection = get_object_or_404(
            InventoryConnection.objects.select_related("provider"), pk=object_id,
        )
        try:
            count = check_erp_connection(
                connection, operator=request.user, audit_context=build_audit_context(request),
            )
        except ERPConnectionError as exc:
            return CustomResponse(
                data={"code": exc.code}, message=str(exc), status=exc.status_code,
            )
        message = "连接成功，已读取可用仓库。" if count else "连接成功，该账号暂无可用仓库。"
        return CustomResponse(data={"warehouse_count": count}, message=message)


class WarehouseSyncPreviewView(ConfigurationView):
    permission_map = {"POST": "inventory.manage_connections"}
    audit_target_type = "inventory_connection"

    def post(self, request, object_id):
        if request.data:
            raise ValidationError({"non_field_errors": ["仓库同步预览无需提交参数。"]})
        connection = get_object_or_404(InventoryConnection.objects.select_related("provider"), pk=object_id)
        try:
            preview = preview_warehouse_sync(
                connection, operator=request.user, audit_context=build_audit_context(request),
            )
        except ERPConnectionError as exc:
            return CustomResponse(data={"code": exc.code}, message=str(exc), status=exc.status_code)
        return CustomResponse(
            data=WarehouseSyncPreviewSerializer(preview).data, message="仓库同步预览已生成。",
        )


class WarehouseSyncConfirmView(ConfigurationView):
    permission_map = {"POST": "inventory.manage_connections"}
    audit_target_type = "inventory_connection"

    def post(self, request, object_id):
        payload = WarehouseSyncConfirmSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        connection = get_object_or_404(InventoryConnection.objects.select_related("provider"), pk=object_id)
        audit_context = build_audit_context(request)
        try:
            result = confirm_warehouse_sync(
                connection, operator=request.user, audit_context=audit_context, **payload.validated_data,
            )
        except ERPConnectionError as exc:
            create_operation_log(
                operator=request.user, module="inventory", action="inventory_connections.warehouse_sync_confirm",
                action_name="确认仓库同步", target_type="inventory_connection", target_id=connection.pk,
                target_name=connection.name, result=OperationLog.Result.FAILED,
                failure_code=exc.code, failure_message=str(exc), audit_context=audit_context,
            )
            return CustomResponse(data={"code": exc.code}, message=str(exc), status=exc.status_code)
        return CustomResponse(data=result, message="仓库同步操作已确认。")
