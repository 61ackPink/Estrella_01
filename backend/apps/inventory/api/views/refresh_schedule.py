"""
-*- coding: utf-8 -*-
@File  : refresh_schedule.py
@Author: 61ackPink
@Time  : 2026/11/29
@Desc  : 提供旧库存刷新计划接口
"""

from django.shortcuts import get_object_or_404

from apps.audit.services import build_audit_context
from apps.inventory.api.serializers.refresh_schedule import RefreshScheduleInfoSerializer, RefreshScheduleUpdateSerializer
from apps.inventory.api.views.base import StockReadView
from apps.inventory.models import InventoryRefreshSchedule
from apps.inventory.services.refresh_schedule import update_refresh_schedule
from apps.overseas_warehouse.models import InventoryStockSource
from common.api.responses import CustomResponse


class StockSourceRefreshScheduleView(StockReadView):
    audit_target_type = "inventory_stock_source"
    audit_target_kwarg = "source_id"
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
