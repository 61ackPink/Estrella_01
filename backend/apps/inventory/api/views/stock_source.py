"""
-*- coding: utf-8 -*-
@File  : stock_source.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 提供仓库来源配置和站点绑定接口
"""

from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import ValidationError

from apps.audit.services import build_audit_context
from apps.inventory.api.serializers.stock_source import (
    RefreshScheduleInfoSerializer,
    RefreshScheduleUpdateSerializer,
    StockSourceBindingSerializer,
    StockSourceCreateSerializer,
    StockSourceSettingsQuerySerializer,
    StockSourceSettingsSerializer,
)
from apps.inventory.api.views.base import StockReadView
from apps.inventory.models import InventoryRefreshSchedule
from apps.overseas_warehouse.models import InventoryStockSource
from apps.inventory.services.configuration import ConfigurationUnchanged
from apps.inventory.services.refresh_schedule import update_refresh_schedule
from apps.inventory.services.stock_source import (
    StockSourceConfigurationError,
    create_stock_source,
    update_stock_source_binding,
)
from common.api.responses import CustomResponse


class StockSourceSettingsView(StockReadView):
    audit_target_type = "inventory_stock_source"
    audit_target_kwarg = "source_id"

    def handle_exception(self, exc):
        if isinstance(exc, StockSourceConfigurationError):
            return CustomResponse(
                data={"code": exc.code}, message=str(exc), status=exc.status_code,
            )
        return super().handle_exception(exc)


class StockSourceSettingsListView(StockSourceSettingsView):
    permission_map = {"GET": "inventory_settings.view", "POST": "inventory.manage_connections"}

    def get(self, request):
        query = StockSourceSettingsQuerySerializer(data=request.query_params.dict())
        query.is_valid(raise_exception=True)
        filters = dict(query.validated_data)
        keyword = filters.pop("keyword", "")
        provider_id = filters.pop("provider_id", None)
        # 设置页也要能看到停用连接下的仓库，便于核对和修正绑定。
        sources = InventoryStockSource.objects.select_related("connection").filter(**filters)
        if provider_id is not None:
            sources = sources.filter(connection__provider_id=provider_id)
        if keyword:
            sources = sources.filter(
                Q(warehouse_code__icontains=keyword) | Q(external_site_code__icontains=keyword),
            )
        sources = sources.order_by("connection__provider_id", "warehouse_code", "id")
        return self.paginated_response(request, sources, StockSourceSettingsSerializer)

    def post(self, request):
        payload = StockSourceCreateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        source = create_stock_source(
            **payload.validated_data, operator=request.user,
            audit_context=build_audit_context(request),
        )
        return CustomResponse(
            data=StockSourceSettingsSerializer(source).data,
            message="仓库来源登记成功。",
            status=status.HTTP_201_CREATED,
        )


class StockSourceSettingsDetailView(StockSourceSettingsView):
    permission_map = {"GET": "inventory_settings.view", "PATCH": "inventory.manage_connections"}

    def get(self, request, source_id):
        source = get_object_or_404(InventoryStockSource.objects.select_related("connection"), pk=source_id)
        return CustomResponse(data=StockSourceSettingsSerializer(source).data, message="获取仓库来源成功。")

    def patch(self, request, source_id):
        payload = StockSourceBindingSerializer(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        try:
            source = update_stock_source_binding(
                source_id=source_id, binding=payload.validated_data, operator=request.user,
                audit_context=build_audit_context(request),
            )
        except ConfigurationUnchanged as exc:
            raise ValidationError({"non_field_errors": ["提交内容没有变化。"]}) from exc
        return CustomResponse(data=StockSourceSettingsSerializer(source).data, message="仓库站点绑定已更新。")


class StockSourceRefreshScheduleView(StockSourceSettingsView):
    permission_map = {"GET": "inventory_settings.view", "PATCH": "inventory.manage_connections"}

    def get(self, request, source_id):
        source = get_object_or_404(InventoryStockSource, pk=source_id)
        schedule = InventoryRefreshSchedule.objects.filter(source=source).first()
        if schedule is None:
            schedule = InventoryRefreshSchedule(source=source)
        return CustomResponse(data=RefreshScheduleInfoSerializer(schedule).data, message="获取库存刷新计划成功。")

    def patch(self, request, source_id):
        payload = RefreshScheduleUpdateSerializer(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        schedule = update_refresh_schedule(
            source_id=source_id, settings=payload.validated_data,
            operator=request.user, audit_context=build_audit_context(request),
        )
        return CustomResponse(data=RefreshScheduleInfoSerializer(schedule).data, message="库存刷新计划已保存。")
