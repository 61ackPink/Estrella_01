"""
-*- coding: utf-8 -*-
@File  : stock_export.py
@Author: 61ackPink
@Time  : 2026/11/29
@Desc  : 把当前仓库的一页实时库存写成 Excel
"""

from io import BytesIO

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

from apps.audit.models import OperationLog
from apps.audit.services import create_operation_log
from apps.inventory.services.live_stock import read_live_stock
from apps.overseas_warehouse.providers.contracts.errors import ERPConnectionError


def export_live_stock(source, *, actor, audit_context, **query):
    try:
        stock = read_live_stock(source, include_images=False, **query)
    except ERPConnectionError as exc:
        _log_export(source, actor, audit_context, result=OperationLog.Result.FAILED, reason=exc.code)
        raise

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "实时库存"
    sheet.append(("仓库", "站点", "ERP SKU", "商品名称", "总库存", "可用库存", "待上架", "备货中", "调拨中", "查询时间"))
    sheet.freeze_panes = "A2"

    for row_index, item in enumerate(stock["results"], start=2):
        values = (
            stock["warehouse_code"], item.site_code, item.external_sku, item.product_name,
            item.total, item.available, item.waiting_for_shelf, item.preparing, item.transferring,
            stock["fetched_at"],
        )
        # 按文本写入，避免 SKU 变成数字、数量丢失精度，或把 ERP 文本当成公式。
        for column, value in enumerate(values, start=1):
            if value is not None:
                cell = sheet.cell(row=row_index, column=column, value=ILLEGAL_CHARACTERS_RE.sub("", str(value)))
                cell.data_type = "s"

    with BytesIO() as output:
        workbook.save(output)
        content = output.getvalue()
    _log_export(source, actor, audit_context, result=OperationLog.Result.SUCCESS)
    return content


def _log_export(source, actor, audit_context, *, result, reason=""):
    create_operation_log(
        operator=actor, module="inventory", action="inventory_stock.export_excel",
        action_name="导出库存 Excel", target_type="inventory_stock_source",
        target_id=source.pk, target_name=source.warehouse_code, result=result, failure_code=reason,
        audit_context=audit_context,
    )
