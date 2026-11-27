"""
-*- coding: utf-8 -*-
@File  : stock_summary.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 提供按内部商品查看跨仓库存的分页接口
"""

from apps.inventory.api.serializers.stock_summary import (
    StockSummaryInfoSerializer,
    StockSummaryQuerySerializer,
)
from apps.inventory.api.views.base import StockReadView
from apps.inventory.services.stock_summary import build_stock_summaries, summary_products
from common.api.pagination import StandardPageNumberPagination


class StockSummaryView(StockReadView):
    def get(self, request):
        query = StockSummaryQuerySerializer(data=request.query_params.dict())
        query.is_valid(raise_exception=True)
        filters = dict(query.validated_data)
        threshold = filters.pop("low_stock_threshold", None)
        products = summary_products(**filters)
        paginator = StandardPageNumberPagination()
        page = paginator.paginate_queryset(products, request, view=self)
        summaries = build_stock_summaries(list(page))
        return paginator.get_paginated_response(
            StockSummaryInfoSerializer(summaries, many=True, context={"low_stock_threshold": threshold}).data,
        )
