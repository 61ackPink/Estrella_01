"""
-*- coding: utf-8 -*-
@File  : stock.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 提供仓库来源、库存快照查询和手动刷新接口
"""

from django.shortcuts import get_object_or_404
from rest_framework.exceptions import ValidationError

from apps.audit.services import build_audit_context
from apps.inventory.api.serializers.stock import (
    StockNavigationQuerySerializer,
    StockRecordQuerySerializer,
    StockRecordSerializer,
    StockSnapshotSerializer,
    StockSourceQuerySerializer,
    StockSourceSerializer,
    StockStatusQuerySerializer,
)
from apps.inventory.api.views.base import StockReadView
from apps.inventory.models import InventoryStockRecord
from apps.inventory.services.guarded_stock_refresh import refresh_stock_manually
from apps.inventory.services.stock_navigation import stock_navigation_options
from apps.inventory.services.stock_query import (
    filter_stock_records,
    scoped_stock_snapshots,
    visible_stock_sources,
)
from common.api.responses import CustomResponse


class StockNavigationView(StockReadView):
    def get(self, request):
        query = StockNavigationQuerySerializer(data=request.query_params.dict())
        query.is_valid(raise_exception=True)
        return CustomResponse(
            data=stock_navigation_options(**query.validated_data),
            message="获取库存查询选项成功。",
        )


class StockSourceListView(StockReadView):
    def get(self, request):
        query = StockSourceQuerySerializer(data=request.query_params.dict())
        query.is_valid(raise_exception=True)
        sources = visible_stock_sources()
        if "provider_id" in query.validated_data:
            sources = sources.filter(connection__provider_id=query.validated_data["provider_id"])
        if "site_id" in query.validated_data:
            sources = sources.filter(site_id=query.validated_data["site_id"])
        return self.paginated_response(request, sources, StockSourceSerializer)


class StockRecordListView(StockReadView):
    def get(self, request, source_id):
        source = get_object_or_404(visible_stock_sources(), pk=source_id)
        query = StockRecordQuerySerializer(data=request.query_params.dict())
        query.is_valid(raise_exception=True)
        filters = dict(query.validated_data)
        snapshot_id = filters.pop("snapshot_id", None)

        snapshots = scoped_stock_snapshots(source)
        if snapshot_id is None:
            snapshot = snapshots.first()
        else:
            # 翻页时可锁定同一份快照，避免刷新后把两次结果混在一起。
            snapshot = get_object_or_404(snapshots, pk=snapshot_id)
        records = snapshot.records.all() if snapshot else InventoryStockRecord.objects.none()
        response = self.paginated_response(
            request, filter_stock_records(records, **filters), StockRecordSerializer,
            context={"low_stock_threshold": filters.get("low_stock_threshold")},
        )
        response.data["snapshot"] = StockSnapshotSerializer(snapshot).data if snapshot else None
        response.data["stock_status"] = "snapshot_available" if snapshot else "not_synced"
        return response


class StockRecordDetailView(StockReadView):
    def get(self, request, source_id, record_id):
        query = StockStatusQuerySerializer(data=request.query_params.dict())
        query.is_valid(raise_exception=True)
        source = get_object_or_404(visible_stock_sources(), pk=source_id)
        snapshots = scoped_stock_snapshots(source)
        record = get_object_or_404(
            InventoryStockRecord.objects.select_related("snapshot").filter(snapshot__in=snapshots),
            pk=record_id,
        )
        return CustomResponse(
            data={
                "snapshot": StockSnapshotSerializer(record.snapshot).data,
                "record": StockRecordSerializer(record, context=query.validated_data).data,
            },
            message="获取库存明细成功。",
        )


class StockRefreshView(StockReadView):
    permission_map = {"POST": "inventory.view"}

    def post(self, request, source_id):
        if request.data:
            raise ValidationError({"non_field_errors": ["库存刷新无需提交参数。"]})
        result = refresh_stock_manually(
            source_id=source_id, operator=request.user, audit_context=build_audit_context(request),
        )
        return CustomResponse(
            data={
                "snapshot": StockSnapshotSerializer(result.snapshot).data,
                "is_stale": result.is_stale,
                "failure_code": result.failure_code,
            },
            message="刷新未成功，已返回上次库存快照。" if result.is_stale else "库存刷新成功。",
        )
