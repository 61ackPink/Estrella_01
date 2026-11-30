"""
-*- coding: utf-8 -*-
@File  : live_stock.py
@Author: 61ackPink
@Time  : 2026/11/28
@Desc  : 提供单仓实时库存和 ERP 商品详情
"""

from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework.permissions import IsAuthenticated

from apps.audit.services import build_audit_context
from apps.inventory.api.serializers.stock import (
    LiveProductDetailQuerySerializer,
    LiveProductDetailSerializer,
    LiveStockPageSerializer,
    LiveStockQuerySerializer,
)
from apps.inventory.api.views.base import StockReadView
from apps.inventory.services.live_stock import read_live_product, read_live_stock
from apps.inventory.services.stock_export import export_live_stock
from apps.overseas_warehouse.services.warehouse_scope import visible_stock_sources
from apps.rbac.permissions import HasRBACPermission
from common.api.responses import CustomResponse


class LiveStockListView(StockReadView):
    def get(self, request):
        query = LiveStockQuerySerializer(data=request.query_params.dict())
        query.is_valid(raise_exception=True)
        params = query.validated_data.copy()
        source = get_object_or_404(visible_stock_sources(), pk=params.pop("source_id"))
        data = read_live_stock(source, **params)
        return CustomResponse(
            data=LiveStockPageSerializer(data).data,
            message="获取实时库存成功。",
            headers={"Cache-Control": "private, no-store"},
        )


class LiveStockProductDetailView(StockReadView):
    def get(self, request):
        query = LiveProductDetailQuerySerializer(data=request.query_params.dict())
        query.is_valid(raise_exception=True)
        source = get_object_or_404(visible_stock_sources(), pk=query.validated_data["source_id"])
        data = read_live_product(source, external_sku=query.validated_data["external_sku"])
        return CustomResponse(
            data=LiveProductDetailSerializer(data).data, message="获取 ERP 商品详情成功。",
            headers={"Cache-Control": "private, no-store"},
        )


class CanViewStockForExport(HasRBACPermission):
    permission_map = {"POST": "inventory.view"}


class LiveStockExportView(StockReadView):
    permission_classes = [IsAuthenticated, HasRBACPermission, CanViewStockForExport]
    permission_map = {"POST": "inventory.export_stock"}
    audit_target_type = "inventory_stock_source"

    def post(self, request):
        query = LiveStockQuerySerializer(data=request.data)
        query.is_valid(raise_exception=True)
        params = query.validated_data.copy()
        source = get_object_or_404(visible_stock_sources(), pk=params.pop("source_id"))
        content = export_live_stock(
            source, actor=request.user, audit_context=build_audit_context(request), **params,
        )
        return HttpResponse(
            content, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={
                "Content-Disposition": 'attachment; filename="inventory-stock.xlsx"',
                "Cache-Control": "private, no-store",
            },
        )
