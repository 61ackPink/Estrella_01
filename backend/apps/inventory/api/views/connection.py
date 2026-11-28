"""
-*- coding: utf-8 -*-
@File  : connection.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 提供 ERP 连接配置和连接测试接口
"""

from django.shortcuts import get_object_or_404
from rest_framework.exceptions import ValidationError

from apps.audit.services import build_audit_context
from apps.inventory.api.serializers.configuration import (
    ConnectionCreateSerializer,
    ConnectionInfoSerializer,
    ConnectionQuerySerializer,
    ConnectionUpdateSerializer,
)
from apps.inventory.api.serializers.warehouse_sync import WarehouseSyncPreviewSerializer
from apps.inventory.api.views.configuration import (
    ConfigurationDetailView,
    ConfigurationListView,
    ConfigurationView,
)
from apps.inventory.erp.errors import ERPConnectionError
from apps.inventory.models import InventoryConnection
from apps.inventory.services.connection import check_erp_connection
from apps.inventory.services.warehouse_sync import preview_warehouse_sync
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
