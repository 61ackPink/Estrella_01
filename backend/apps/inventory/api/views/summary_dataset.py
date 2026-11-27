"""
-*- coding: utf-8 -*-
@File  : summary_dataset.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 提供跨仓汇总数据集的创建、翻页和导出接口
"""

from django.http import HttpResponse
from rest_framework import status

from apps.audit.services import build_audit_context

from apps.inventory.api.serializers.stock_summary import (
    StockSummaryDatasetCreateSerializer,
    StockSummaryDatasetInfoSerializer,
    StockSummaryInfoSerializer,
)
from apps.inventory.api.views.base import StockReadView
from apps.inventory.services.summary_dataset import (
    SummaryDatasetError,
    create_summary_dataset,
    get_summary_dataset,
)
from apps.inventory.services.summary_export import EXPORT_VERSION, export_summary_dataset
from apps.rbac.permissions import HasRBACPermission
from common.api.pagination import StandardPageNumberPagination
from common.api.responses import CustomResponse


class SummaryDatasetView(StockReadView):
    def handle_exception(self, exc):
        if isinstance(exc, SummaryDatasetError):
            return CustomResponse(
                data={"code": exc.code}, message=str(exc), status=exc.status_code,
            )
        return super().handle_exception(exc)


class SummaryDatasetCreateView(SummaryDatasetView):
    permission_map = {"POST": "inventory.view"}

    def post(self, request):
        payload = StockSummaryDatasetCreateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        dataset = create_summary_dataset(owner=request.user, filters=payload.validated_data)
        return CustomResponse(
            data=StockSummaryDatasetInfoSerializer(dataset).data,
            message="跨仓汇总数据集已生成。",
            status=status.HTTP_201_CREATED,
        )


class SummaryDatasetDetailView(SummaryDatasetView):
    def get(self, request, dataset_id):
        dataset = get_summary_dataset(owner=request.user, dataset_id=dataset_id)
        paginator = StandardPageNumberPagination()
        page = paginator.paginate_queryset(dataset.rows, request, view=self)
        response = paginator.get_paginated_response(StockSummaryInfoSerializer(page, many=True).data)
        response.data["dataset"] = StockSummaryDatasetInfoSerializer(dataset).data
        return response


class CanViewSummaryForExport(HasRBACPermission):
    permission_map = {"POST": "inventory.view"}


class SummaryDatasetExportView(SummaryDatasetView):
    # 导出是单独授权的，保存数据集后失去查看权限也不能继续下载。
    permission_classes = [*SummaryDatasetView.permission_classes, CanViewSummaryForExport]
    permission_map = {"POST": "inventory.export_excel"}
    audit_target_type = "inventory_summary_dataset"
    audit_target_kwarg = "dataset_id"

    def post(self, request, dataset_id):
        content = export_summary_dataset(
            owner=request.user, dataset_id=dataset_id, audit_context=build_audit_context(request),
        )
        response = HttpResponse(
            content,
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = f'attachment; filename="inventory-summary-{dataset_id}.xlsx"'
        response["Cache-Control"] = "private, no-store"
        response["X-Export-Version"] = EXPORT_VERSION
        return response
