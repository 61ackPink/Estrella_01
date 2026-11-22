"""
-*- coding: utf-8 -*-
@File  : product_excel_export_file_service.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品 Excel 导出文件生成与审计服务
"""

from dataclasses import dataclass

from django.core.exceptions import ObjectDoesNotExist
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from apps.audit.services import create_operation_log
from apps.products.exceptions import ProductExcelExportError
from apps.products.services.product_excel_export_service import (
    ProductExcelExportPlan,
    prepare_product_excel_export,
)
from apps.products.services.product_excel_template_service import (
    PRODUCT_EXCEL_RELATION_SEPARATOR,
)
from common.excel import serialize_workbook


PRODUCT_EXCEL_EXPORT_VERSION = "product-export-v1"


@dataclass(frozen=True)
class ProductExcelExportResult:
    """返回商品导出文件及其公开响应元数据。"""

    content: bytes
    filename: str
    total_count: int
    includes_sensitive: bool


def export_products_to_excel(
    *,
    scope,
    operator,
    field_codes=None,
    product_ids=None,
    filters=None,
    can_view_sensitive=False,
    audit_context=None,
):
    """生成商品导出文件，并在返回文件前写入一条脱敏审计日志。"""
    plan = prepare_product_excel_export(
        scope=scope,
        field_codes=field_codes,
        product_ids=product_ids,
        filters=filters,
        can_view_sensitive=can_view_sensitive,
    )
    products = list(plan.queryset)
    if len(products) != plan.total_count:
        raise ProductExcelExportError(
            "商品数据在导出期间发生变化，请重新导出。",
            code="product_excel_export_data_changed",
        )

    generated_at = timezone.localtime()
    content = _build_product_export_workbook(
        products,
        plan=plan,
        scope=scope,
        generated_at=generated_at,
    )
    create_operation_log(
        operator=operator,
        module="products",
        action="products.export_excel",
        action_name="导出商品 Excel",
        target_type="product_export",
        changes={
            "export_scope": scope,
            "exported_count": plan.total_count,
            "exported_fields": [
                field.code
                for field in plan.fields
            ],
            "includes_sensitive_fields": plan.includes_sensitive,
            "requested_product_count": (
                len(product_ids or ())
                if product_ids is not None
                else None
            ),
            "filter_fields": sorted((filters or {}).keys()),
        },
        audit_context=audit_context,
    )

    return ProductExcelExportResult(
        content=content,
        filename=(
            "product-export-"
            f"{generated_at.strftime('%Y%m%d-%H%M%S')}.xlsx"
        ),
        total_count=plan.total_count,
        includes_sensitive=plan.includes_sensitive,
    )


def _build_product_export_workbook(
    products,
    *,
    plan,
    scope,
    generated_at,
):
    """按字段契约生成数据、字段说明和隐藏元数据工作表。"""
    workbook = Workbook()
    data_sheet = workbook.active
    data_sheet.title = "商品数据"
    _build_export_data_sheet(data_sheet, products, plan=plan)
    _build_export_field_sheet(workbook, plan=plan)
    _build_export_metadata_sheet(
        workbook,
        plan=plan,
        scope=scope,
        generated_at=generated_at,
    )
    return serialize_workbook(workbook)


def _build_export_data_sheet(sheet, products, *, plan):
    """写入稳定字段编码表头和商品数据。"""
    header_fill = PatternFill("solid", fgColor="1F4E78")
    header_font = Font(color="FFFFFF", bold=True)
    sheet.freeze_panes = "A2"
    sheet.row_dimensions[1].height = 30

    for column_index, field in enumerate(plan.fields, start=1):
        cell = sheet.cell(
            row=1,
            column=column_index,
            value=field.code,
        )
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(
            horizontal="center",
            vertical="center",
        )
        permission = (
            "；敏感字段，需要 products.view_sensitive 权限"
            if field.sensitive
            else ""
        )
        cell.comment = Comment(
            f"{field.label}{permission}",
            "Estrella",
        )
        width = 40 if field.code in {
            "description_zh",
            "description_en",
            "image_urls",
            "purchase_url",
            "purchase_notes",
        } else max(15, min(len(field.code) + 4, 26))
        sheet.column_dimensions[
            get_column_letter(column_index)
        ].width = width

    for row_index, product in enumerate(products, start=2):
        for column_index, field in enumerate(plan.fields, start=1):
            value = _get_product_export_value(product, field.code)
            cell = sheet.cell(
                row=row_index,
                column=column_index,
                value=_normalize_excel_value(value),
            )
            if field.code in {"created_at", "updated_at"} and value:
                cell.number_format = "yyyy-mm-dd hh:mm:ss"
            cell.alignment = Alignment(vertical="top", wrap_text=True)

    last_column = get_column_letter(len(plan.fields))
    sheet.auto_filter.ref = f"A1:{last_column}{max(sheet.max_row, 1)}"


def _build_export_field_sheet(workbook, *, plan):
    """写入所选字段的中文名称和敏感标记。"""
    sheet = workbook.create_sheet("字段说明")
    sheet.append(["字段编码", "中文名称", "是否敏感"])
    for field in plan.fields:
        sheet.append(
            [
                field.code,
                field.label,
                "是" if field.sensitive else "否",
            ]
        )

    for cell in sheet[1]:
        cell.fill = PatternFill("solid", fgColor="D9EAF7")
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal="center")
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = f"A1:C{sheet.max_row}"
    sheet.column_dimensions["A"].width = 28
    sheet.column_dimensions["B"].width = 24
    sheet.column_dimensions["C"].width = 14


def _build_export_metadata_sheet(
    workbook,
    *,
    plan,
    scope,
    generated_at,
):
    """写入机器可读且不包含商品实际值的隐藏导出元数据。"""
    sheet = workbook.create_sheet("导出信息")
    metadata = (
        ("export_version", PRODUCT_EXCEL_EXPORT_VERSION),
        ("entity", "internal_product"),
        ("scope", scope),
        ("total_count", plan.total_count),
        ("includes_sensitive", plan.includes_sensitive),
        (
            "field_codes",
            PRODUCT_EXCEL_RELATION_SEPARATOR.join(
                field.code
                for field in plan.fields
            ),
        ),
        ("generated_at", generated_at.isoformat()),
    )
    for key, value in metadata:
        sheet.append([key, value])
    sheet.sheet_state = "hidden"


def _get_product_export_value(product, field_code):
    """把一个商品字段编码映射为可写入 Excel 的值。"""
    if field_code == "status_label":
        return product.get_status_display()
    if field_code == "category_names":
        return PRODUCT_EXCEL_RELATION_SEPARATOR.join(
            relation.category.name
            for relation in product.ordered_category_relations
        )
    if field_code == "tag_names":
        return PRODUCT_EXCEL_RELATION_SEPARATOR.join(
            relation.tag.name
            for relation in product.ordered_tag_relations
        )
    if field_code == "image_asset_ids":
        return PRODUCT_EXCEL_RELATION_SEPARATOR.join(
            str(relation.image_asset_id)
            for relation in product.ordered_image_relations
        )
    if field_code == "image_urls":
        return PRODUCT_EXCEL_RELATION_SEPARATOR.join(
            relation.image_asset.file.url
            for relation in product.ordered_image_relations
        )
    if field_code in {"created_by", "updated_by"}:
        user = getattr(product, field_code)
        return user.username if user else ""
    if field_code in {
        "purchase_cost",
        "purchase_currency",
        "reference_price",
        "reference_currency",
        "purchase_url",
        "contact_phone",
        "purchase_notes",
    }:
        try:
            sensitive_info = product.sensitive_info
        except ObjectDoesNotExist:
            return ""
        return getattr(sensitive_info, field_code)

    return getattr(product, field_code)


def _normalize_excel_value(value):
    """转换时区并防止用户文本被 Excel 解释为公式。"""
    if value is None:
        return ""
    if hasattr(value, "tzinfo"):
        if timezone.is_aware(value):
            return timezone.localtime(value).replace(tzinfo=None)
        return value
    if isinstance(value, str):
        stripped_value = value.lstrip()
        if (
            stripped_value.startswith(("=", "+", "-", "@"))
            or value.startswith(("\t", "\r"))
        ):
            return f"'{value}"
    return value
