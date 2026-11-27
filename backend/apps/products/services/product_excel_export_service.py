"""
-*- coding: utf-8 -*-
@File  : product_excel_export_service.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品 Excel 导出字段契约与查询范围服务
"""

from dataclasses import dataclass

from django.db.models import Case, IntegerField, When
from django.db.models.query import QuerySet

from apps.products.exceptions import ProductExcelExportError
from apps.products.services.product_query_service import get_product_queryset


PRODUCT_EXCEL_EXPORT_SCOPE_SELECTED = "selected"
PRODUCT_EXCEL_EXPORT_SCOPE_FILTERED = "filtered"
PRODUCT_EXCEL_EXPORT_SCOPES = (
    PRODUCT_EXCEL_EXPORT_SCOPE_SELECTED,
    PRODUCT_EXCEL_EXPORT_SCOPE_FILTERED,
)
PRODUCT_EXCEL_EXPORT_MAX_ROWS = 5000


@dataclass(frozen=True)
class ProductExcelExportField:
    """描述一个可选择且顺序稳定的商品导出字段。"""

    code: str
    label: str
    sensitive: bool = False
    default: bool = True


@dataclass(frozen=True)
class ProductExcelExportPlan:
    """保存已经完成权限和范围校验的商品导出计划。"""

    queryset: QuerySet
    fields: tuple[ProductExcelExportField, ...]
    total_count: int
    includes_sensitive: bool


PRODUCT_EXCEL_EXPORT_FIELDS = (
    ProductExcelExportField("id", "商品编号"),
    ProductExcelExportField("sku", "内部 SKU"),
    ProductExcelExportField("name_zh", "中文名称"),
    ProductExcelExportField("name_en", "英文名称"),
    ProductExcelExportField("description_zh", "中文描述"),
    ProductExcelExportField("description_en", "英文描述"),
    ProductExcelExportField("length_cm", "长度（cm）"),
    ProductExcelExportField("width_cm", "宽度（cm）"),
    ProductExcelExportField("height_cm", "高度（cm）"),
    ProductExcelExportField("weight_g", "重量（g）"),
    ProductExcelExportField("status", "商品状态编码"),
    ProductExcelExportField("status_label", "商品状态"),
    ProductExcelExportField("category_names", "分类名称"),
    ProductExcelExportField("tag_names", "标签名称"),
    ProductExcelExportField("image_asset_ids", "图片资源 ID"),
    ProductExcelExportField("image_urls", "图片公开链接"),
    ProductExcelExportField("created_by", "创建人"),
    ProductExcelExportField("updated_by", "最后修改人"),
    ProductExcelExportField("created_at", "创建时间"),
    ProductExcelExportField("updated_at", "更新时间"),
    ProductExcelExportField(
        "purchase_cost",
        "采购成本",
        sensitive=True,
        default=False,
    ),
    ProductExcelExportField(
        "purchase_currency",
        "采购币种",
        sensitive=True,
        default=False,
    ),
    ProductExcelExportField(
        "reference_price",
        "参考售价",
        sensitive=True,
        default=False,
    ),
    ProductExcelExportField(
        "reference_currency",
        "参考售价币种",
        sensitive=True,
        default=False,
    ),
    ProductExcelExportField(
        "purchase_url",
        "采购链接",
        sensitive=True,
        default=False,
    ),
    ProductExcelExportField(
        "contact_phone",
        "联系电话",
        sensitive=True,
        default=False,
    ),
    ProductExcelExportField(
        "purchase_notes",
        "采购备注",
        sensitive=True,
        default=False,
    ),
)
PRODUCT_EXCEL_EXPORT_FIELD_MAP = {
    field.code: field
    for field in PRODUCT_EXCEL_EXPORT_FIELDS
}
PRODUCT_EXCEL_EXPORT_DEFAULT_FIELD_CODES = tuple(
    field.code
    for field in PRODUCT_EXCEL_EXPORT_FIELDS
    if field.default
)


def prepare_product_excel_export(
    *,
    scope,
    field_codes=None,
    product_ids=None,
    filters=None,
    can_view_sensitive=False,
):
    """校验导出字段和商品范围，返回不执行文件写出的导出计划。"""
    fields = resolve_product_excel_export_fields(
        field_codes,
        can_view_sensitive=can_view_sensitive,
    )
    queryset = get_product_excel_export_queryset(
        scope=scope,
        product_ids=product_ids,
        filters=filters,
        include_sensitive=any(field.sensitive for field in fields),
    )
    total_count = queryset.count()
    if total_count == 0:
        raise ProductExcelExportError(
            "没有符合当前导出范围的商品。",
            code="product_excel_export_empty",
        )
    if total_count > PRODUCT_EXCEL_EXPORT_MAX_ROWS:
        raise ProductExcelExportError(
            f"商品 Excel 一次最多导出 {PRODUCT_EXCEL_EXPORT_MAX_ROWS} 条。",
            code="product_excel_export_row_limit_exceeded",
            details={"max_rows": PRODUCT_EXCEL_EXPORT_MAX_ROWS},
        )

    return ProductExcelExportPlan(
        queryset=queryset,
        fields=fields,
        total_count=total_count,
        includes_sensitive=any(field.sensitive for field in fields),
    )


def resolve_product_excel_export_fields(
    field_codes=None,
    *,
    can_view_sensitive,
):
    """按调用方顺序解析字段，并执行敏感字段查看权限检查。"""
    selected_codes = tuple(
        field_codes
        if field_codes is not None
        else PRODUCT_EXCEL_EXPORT_DEFAULT_FIELD_CODES
    )
    if not selected_codes:
        raise ProductExcelExportError(
            "商品 Excel 至少选择一个导出字段。",
            code="product_excel_export_fields_empty",
        )
    if len(selected_codes) != len(set(selected_codes)):
        raise ProductExcelExportError(
            "商品 Excel 导出字段不能重复。",
            code="product_excel_export_fields_duplicate",
        )

    invalid_codes = [
        code
        for code in selected_codes
        if code not in PRODUCT_EXCEL_EXPORT_FIELD_MAP
    ]
    if invalid_codes:
        raise ProductExcelExportError(
            "商品 Excel 包含不支持的导出字段。",
            code="product_excel_export_fields_invalid",
            details={"invalid_fields": invalid_codes},
        )

    fields = tuple(
        PRODUCT_EXCEL_EXPORT_FIELD_MAP[code]
        for code in selected_codes
    )
    sensitive_codes = [
        field.code
        for field in fields
        if field.sensitive
    ]
    if sensitive_codes and not can_view_sensitive:
        raise ProductExcelExportError(
            "导出商品敏感字段需要查看商品敏感资料权限。",
            code="product_excel_export_sensitive_permission_required",
            details={"sensitive_fields": sensitive_codes},
        )

    return fields


def get_product_excel_export_queryset(
    *,
    scope,
    product_ids=None,
    filters=None,
    include_sensitive=False,
):
    """复用商品列表筛选，并为选中范围保持调用方提交顺序。"""
    if scope not in PRODUCT_EXCEL_EXPORT_SCOPES:
        raise ProductExcelExportError(
            "商品 Excel 导出范围无效。",
            code="product_excel_export_scope_invalid",
        )

    queryset = get_product_queryset(filters=filters)
    if scope == PRODUCT_EXCEL_EXPORT_SCOPE_SELECTED:
        if filters is not None:
            raise ProductExcelExportError(
                "按选中商品导出时不能同时提交筛选条件。",
                code="product_excel_export_filters_not_allowed",
            )
        selected_ids = tuple(product_ids or ())
        if not selected_ids:
            raise ProductExcelExportError(
                "按选中商品导出时必须提交商品编号。",
                code="product_excel_export_product_ids_required",
            )
        if len(selected_ids) != len(set(selected_ids)):
            raise ProductExcelExportError(
                "商品 Excel 导出的商品编号不能重复。",
                code="product_excel_export_product_ids_duplicate",
            )
        if len(selected_ids) > PRODUCT_EXCEL_EXPORT_MAX_ROWS:
            raise ProductExcelExportError(
                f"商品 Excel 一次最多导出 "
                f"{PRODUCT_EXCEL_EXPORT_MAX_ROWS} 条。",
                code="product_excel_export_row_limit_exceeded",
                details={"max_rows": PRODUCT_EXCEL_EXPORT_MAX_ROWS},
            )

        existing_ids = set(
            queryset.filter(pk__in=selected_ids).values_list(
                "pk",
                flat=True,
            )
        )
        missing_ids = [
            product_id
            for product_id in selected_ids
            if product_id not in existing_ids
        ]
        if missing_ids:
            raise ProductExcelExportError(
                "部分待导出商品不存在或不在当前筛选范围内。",
                code="product_excel_export_products_not_found",
                details={"missing_product_ids": missing_ids},
            )

        order_expression = Case(
            *[
                When(pk=product_id, then=position)
                for position, product_id in enumerate(selected_ids)
            ],
            output_field=IntegerField(),
        )
        queryset = queryset.filter(pk__in=selected_ids).order_by(
            order_expression,
        )

    if (
        scope == PRODUCT_EXCEL_EXPORT_SCOPE_FILTERED
        and product_ids is not None
    ):
        raise ProductExcelExportError(
            "按筛选结果导出时不能提交商品编号。",
            code="product_excel_export_product_ids_not_allowed",
        )

    if include_sensitive:
        queryset = queryset.select_related("sensitive_info")

    return queryset
