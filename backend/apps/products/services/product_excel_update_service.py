"""
-*- coding: utf-8 -*-
@File  : product_excel_update_service.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品 Excel 更新模板原子执行服务
"""

from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction

from apps.products.exceptions import (
    ProductExcelImportError,
    ProductManageError,
)
from apps.products.services.product_excel_preview_service import (
    preview_product_excel,
)
from apps.products.services.product_excel_template_service import (
    PRODUCT_EXCEL_TEMPLATE_VERSION,
)
from apps.products.services.product_update_service import update_product


PRODUCT_EXCEL_UPDATE_ORDINARY_FIELDS = {
    "name_zh",
    "name_en",
    "description_zh",
    "description_en",
    "length_cm",
    "width_cm",
    "height_cm",
    "weight_g",
}
PRODUCT_EXCEL_UPDATE_DECIMAL_FIELDS = {
    "length_cm",
    "width_cm",
    "height_cm",
    "weight_g",
    "purchase_cost",
    "reference_price",
}
PRODUCT_EXCEL_UPDATE_SENSITIVE_FIELDS = {
    "purchase_cost",
    "purchase_currency",
    "reference_price",
    "reference_currency",
    "purchase_url",
    "contact_phone",
    "purchase_notes",
}


@transaction.atomic
def import_products_from_update_excel(
    uploaded_file,
    *,
    operator,
    can_update_sensitive,
    audit_context,
):
    """重新完整校验更新模板，并在一个事务中更新全部商品。"""
    preview = preview_product_excel(
        uploaded_file,
        can_update_sensitive=can_update_sensitive,
    )
    if preview["template_type"] != "update":
        raise ProductExcelImportError(
            "这个接口只接受商品更新模板。",
            code="product_excel_update_template_required",
        )

    if not preview["can_import"]:
        raise ProductExcelImportError(
            "商品 Excel 仍有校验错误，不能执行更新导入。",
            code="product_excel_validation_failed",
            details={"preview": preview},
        )

    results = []
    for row in preview["rows"]:
        data = row["data"]
        update_data = {
            field: _normalize_decimal(field, data[field])
            for field in PRODUCT_EXCEL_UPDATE_ORDINARY_FIELDS
            if field in data
        }
        if "category_ids" in data:
            update_data["category_ids"] = data["category_ids"]
        if "tag_ids" in data:
            update_data["tag_ids"] = data["tag_ids"]
        if "image_asset_ids" in data:
            update_data["image_ids"] = data["image_asset_ids"]

        sensitive_data = {
            field: _normalize_decimal(field, data[field])
            for field in PRODUCT_EXCEL_UPDATE_SENSITIVE_FIELDS
            if field in data
        }
        if sensitive_data:
            update_data["sensitive_data"] = sensitive_data

        try:
            product = update_product(
                product_id=row["product_id"],
                operator=operator,
                audit_context=audit_context,
                audit_changes={
                    "excel_import": {
                        "template_version": (
                            PRODUCT_EXCEL_TEMPLATE_VERSION
                        ),
                        "template_type": "update",
                        "row_number": row["row_number"],
                    },
                },
                **update_data,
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
        except DjangoValidationError as exc:
            raise ProductExcelImportError(
                "商品 Excel 执行前数据状态已经变化，请重新预览。",
                code="product_excel_data_changed",
                details={
                    "row_number": row["row_number"],
                    "cause_code": "product_validation_changed",
                    "cause_message": "商品当前数据不再满足更新规则。",
                },
            ) from exc

        results.append(
            {
                "row_number": row["row_number"],
                "product_id": product.pk,
                "sku": product.sku,
                "name_zh": product.name_zh,
                "status": product.status,
                "changed_fields": row["changed_fields"],
            }
        )

    return {
        "batch_id": audit_context["batch_id"],
        "template_version": PRODUCT_EXCEL_TEMPLATE_VERSION,
        "template_type": "update",
        "updated_count": len(results),
        "results": results,
    }


def _normalize_decimal(field, value):
    """把预览响应使用的数值字符串恢复为 Decimal。"""
    if field in PRODUCT_EXCEL_UPDATE_DECIMAL_FIELDS:
        return Decimal(value)

    return value
