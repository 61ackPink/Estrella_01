"""
-*- coding: utf-8 -*-
@File  : views.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 提供海外仓服务商与站点配置接口
"""

from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.services import build_audit_context
from apps.inventory.api.serializers import (
    ConnectionCreateSerializer,
    ConnectionInfoSerializer,
    ConnectionQuerySerializer,
    ConnectionUpdateSerializer,
    ProviderCreateSerializer,
    ProviderInfoSerializer,
    ProviderQuerySerializer,
    ProviderUpdateSerializer,
    SiteCreateSerializer,
    SiteInfoSerializer,
    SiteQuerySerializer,
    SiteUpdateSerializer,
)
from apps.inventory.erp.errors import ERPConnectionError
from apps.inventory.models import InventoryConnection, InventoryProvider, InventorySite
from apps.inventory.services import (
    ConfigurationUnchanged,
    DuplicateConfigurationCode,
    check_erp_connection,
    create_configuration,
    update_configuration,
)
from apps.rbac.permissions import HasRBACPermission
from common.api.pagination import StandardPageNumberPagination
from common.api.responses import CustomResponse


class ConfigurationView(APIView):
    permission_classes = [IsAuthenticated, HasRBACPermission]
    audit_target_kwarg = "object_id"

    def audit_arguments(self, request):
        return {
            "target_type": self.audit_target_type,
            "label": self.label,
            "operator": request.user,
            "audit_context": build_audit_context(request),
        }


class ConfigurationListView(ConfigurationView):
    permission_map = {"GET": "inventory_settings.view", "POST": "inventory.manage_providers"}

    def get(self, request):
        # 普通字典保留缺省语义，避免 DRF 把未传的布尔筛选当作表单未勾选。
        query = self.query_serializer(data=request.query_params.dict())
        query.is_valid(raise_exception=True)
        filters = dict(query.validated_data)
        keyword = filters.pop("keyword", "")
        queryset = self.model.objects.filter(**filters)
        if keyword:
            queryset = queryset.filter(Q(name__icontains=keyword) | Q(code__icontains=keyword))

        paginator = StandardPageNumberPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response(self.info_serializer(page, many=True).data)

    def post(self, request):
        serializer = self.create_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            instance = create_configuration(
                self.model, serializer.validated_data, **self.audit_arguments(request),
            )
        except DuplicateConfigurationCode as exc:
            raise ValidationError({"code": [self.duplicate_message]}) from exc
        return CustomResponse(
            data=self.info_serializer(instance).data,
            message=f"{self.label}创建成功。",
            status=status.HTTP_201_CREATED,
        )


class ConfigurationDetailView(ConfigurationView):
    permission_map = {"GET": "inventory_settings.view", "PATCH": "inventory.manage_providers"}

    def get(self, request, object_id):
        instance = get_object_or_404(self.model, pk=object_id)
        return CustomResponse(
            data=self.info_serializer(instance).data,
            message=f"获取{self.label}成功。",
        )

    def patch(self, request, object_id):
        serializer = self.update_serializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            instance = update_configuration(
                self.model, object_id, serializer.validated_data, **self.audit_arguments(request),
            )
        except ConfigurationUnchanged as exc:
            raise ValidationError({"non_field_errors": ["提交内容没有变化。"]}) from exc
        return CustomResponse(
            data=self.info_serializer(instance).data,
            message=f"{self.label}修改成功。",
        )


class ProviderListView(ConfigurationListView):
    model = InventoryProvider
    info_serializer = ProviderInfoSerializer
    query_serializer = ProviderQuerySerializer
    create_serializer = ProviderCreateSerializer
    label = "海外仓服务商"
    audit_target_type = "inventory_provider"
    duplicate_message = "服务商编码已存在。"


class ProviderDetailView(ConfigurationDetailView):
    model = InventoryProvider
    info_serializer = ProviderInfoSerializer
    update_serializer = ProviderUpdateSerializer
    label = "海外仓服务商"
    audit_target_type = "inventory_provider"


class SiteListView(ConfigurationListView):
    model = InventorySite
    info_serializer = SiteInfoSerializer
    query_serializer = SiteQuerySerializer
    create_serializer = SiteCreateSerializer
    label = "海外仓站点"
    audit_target_type = "inventory_site"
    duplicate_message = "该服务商下的站点编码已存在。"


class SiteDetailView(ConfigurationDetailView):
    model = InventorySite
    info_serializer = SiteInfoSerializer
    update_serializer = SiteUpdateSerializer
    label = "海外仓站点"
    audit_target_type = "inventory_site"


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
