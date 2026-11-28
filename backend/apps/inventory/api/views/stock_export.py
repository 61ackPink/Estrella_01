"""
-*- coding: utf-8 -*-
@File  : stock_export.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 提供单仓库存快照的 Excel 下载接口
"""

from apps.audit.services import build_audit_context
from apps.inventory.api.serializers.stock_export import StockDetailExportSerializer
from apps.inventory.api.views.base import CanViewStockForExport, StockReadView, stock_excel_response
from apps.inventory.services.stock_detail_export import (
    EXPORT_VERSION,
    StockDetailExportTooLarge,
    export_stock_details,
)
from common.api.responses import CustomResponse


class StockDetailExportView(StockReadView):
    permission_classes = [*StockReadView.permission_classes, CanViewStockForExport]
    permission_map = {"POST": "inventory.export_excel"}
    audit_target_type = "inventory_stock_source"
    audit_target_kwarg = "source_id"

    def post(self, request, source_id):
        payload = StockDetailExportSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        filters = dict(payload.validated_data)
        snapshot_id = filters.pop("snapshot_id")
        record_ids = filters.pop("record_ids", None)
        fields = filters.pop("fields", None)
        try:
            content = export_stock_details(
                source_id=source_id, snapshot_id=snapshot_id, filters=filters,
                record_ids=record_ids, fields=fields,
                operator=request.user, audit_context=build_audit_context(request),
            )
        except StockDetailExportTooLarge:
            return CustomResponse(
                data={"code": "inventory_stock_export_too_large"},
                message="单次最多导出 10000 条，请缩小筛选范围。",
                status=400,
            )
        return stock_excel_response(
            content, filename=f"inventory-stock-{source_id}-{snapshot_id}.xlsx", version=EXPORT_VERSION,
        )
