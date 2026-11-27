"""
-*- coding: utf-8 -*-
@File  : summary_dataset.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 提供跨仓汇总数据集的创建和翻页接口
"""

from rest_framework import status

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
