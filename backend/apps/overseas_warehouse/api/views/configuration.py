"""
-*- coding: utf-8 -*-
@File  : configuration.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 服务商、站点和连接配置共用的查询与保存处理
"""

from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.services import build_audit_context
from apps.overseas_warehouse.services.configuration import (
    ConfigurationUnchanged,
    DuplicateConfigurationCode,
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
