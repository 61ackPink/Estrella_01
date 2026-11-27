"""
-*- coding: utf-8 -*-
@File  : stock.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 提供仓库来源和库存快照的只读接口
"""

from django.shortcuts import get_object_or_404

from apps.inventory.api.serializers.stock import (
    StockRecordQuerySerializer,
    StockRecordSerializer,
    StockSnapshotSerializer,
    StockSourceQuerySerializer,
    StockSourceSerializer,
)
from apps.inventory.api.views.base import StockReadView
from apps.inventory.models import InventoryStockRecord
from apps.inventory.services.stock_query import (
    filter_stock_records,
    scoped_stock_snapshots,
    visible_stock_sources,
)
from common.api.responses import CustomResponse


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
        )
        response.data["snapshot"] = StockSnapshotSerializer(snapshot).data if snapshot else None
        response.data["stock_status"] = "snapshot_available" if snapshot else "not_synced"
        return response


class StockRecordDetailView(StockReadView):
    def get(self, request, source_id, record_id):
        source = get_object_or_404(visible_stock_sources(), pk=source_id)
        snapshots = scoped_stock_snapshots(source)
        record = get_object_or_404(
            InventoryStockRecord.objects.select_related("snapshot").filter(snapshot__in=snapshots),
            pk=record_id,
        )
        return CustomResponse(
            data={
                "snapshot": StockSnapshotSerializer(record.snapshot).data,
                "record": StockRecordSerializer(record).data,
            },
            message="获取库存明细成功。",
        )
