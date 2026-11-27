"""
-*- coding: utf-8 -*-
@File  : product_excel_import_service.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品 Excel 新增模板原子导入服务
"""

from decimal import Decimal

from django.db import transaction

from apps.products.exceptions import (
    ProductExcelImportError,
    ProductManageError,
)
from apps.products.services.product_create_service import create_product
from apps.products.services.product_excel_preview_service import (
    preview_product_excel,
)
from apps.products.services.product_excel_template_service import (
    PRODUCT_EXCEL_TEMPLATE_VERSION,
)


PRODUCT_EXCEL_ORDINARY_FIELDS = {
    "sku",
    "name_zh",
    "name_en",
    "description_zh",
    "description_en",
    "length_cm",
    "width_cm",
    "height_cm",
    "weight_g",
}
PRODUCT_EXCEL_DECIMAL_FIELDS = {
    "length_cm",
    "width_cm",
    "height_cm",
    "weight_g",
    "purchase_cost",
    "reference_price",
}
PRODUCT_EXCEL_SENSITIVE_FIELDS = {
    "purchase_cost",
    "purchase_currency",
    "reference_price",
    "reference_currency",
    "purchase_url",
    "contact_phone",
    "purchase_notes",
}


@transaction.atomic
def import_products_from_create_excel(
    uploaded_file,
    *,
    operator,
    can_update_sensitive,
    audit_context,
):
    """重新完整校验新增模板，并在一个事务中导入全部商品。"""
    preview = preview_product_excel(
        uploaded_file,
        can_update_sensitive=can_update_sensitive,
    )
    if preview["template_type"] != "create":
        raise ProductExcelImportError(
            "这个接口只接受商品新增模板。",
            code="product_excel_create_template_required",
        )

    if not preview["can_import"]:
        raise ProductExcelImportError(
            "商品 Excel 仍有校验错误，不能执行新增导入。",
            code="product_excel_validation_failed",
            details={"preview": preview},
        )

    results = []
    for row in preview["rows"]:
        data = row["data"]
        category_ids = data.get("category_ids", [])
        if data.get("category_names") == ["未分类"]:
            category_ids = []
        ordinary_data = {
            field: _normalize_decimal(field, data[field])
            for field in PRODUCT_EXCEL_ORDINARY_FIELDS
            if field in data
        }
        sensitive_data = {
            field: _normalize_decimal(field, data[field])
            for field in PRODUCT_EXCEL_SENSITIVE_FIELDS
            if field in data
        }
        try:
            product = create_product(
                operator=operator,
                audit_context=audit_context,
                category_ids=category_ids,
                tag_ids=data.get("tag_ids", []),
                image_ids=data.get("image_asset_ids", []),
                sensitive_data=sensitive_data,
                audit_changes={
                    "excel_import": {
                        "template_version": PRODUCT_EXCEL_TEMPLATE_VERSION,
                        "template_type": "create",
                        "row_number": row["row_number"],
                    },
                },
                **ordinary_data,
            )
        except ProductManageError as exc:
            raise ProductExcelImportError(
                "商品 Excel 执行前数据状态已经变化，请重新预览。",
                code="product_excel_data_changed",
                details={
                    "row_number": row["row_number"],
                    "cause_code": exc.code,
                    "cause_message": exc.message,
                },
            ) from exc
        results.append(
            {
                "row_number": row["row_number"],
                "product_id": product.pk,
                "sku": product.sku,
                "name_zh": product.name_zh,
                "status": product.status,
            }
        )

    return {
        "batch_id": audit_context["batch_id"],
        "template_version": PRODUCT_EXCEL_TEMPLATE_VERSION,
        "template_type": "create",
        "imported_count": len(results),
        "results": results,
    }


def _normalize_decimal(field, value):
    """把预览响应使用的数值字符串恢复为 Decimal。"""
    if field in PRODUCT_EXCEL_DECIMAL_FIELDS:
        return Decimal(value)

    return value
