"""
-*- coding: utf-8 -*-
@File  : product_excel_preview_service.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品 Excel 文件解析、逐行校验和只读预览服务
"""

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile, ZipFile

from django.core.exceptions import (
    ObjectDoesNotExist,
    ValidationError as DjangoValidationError,
)
from django.core.validators import URLValidator
from django.db.models.functions import Lower
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from apps.assets.models import ImageAsset
from apps.products.exceptions import ProductExcelPreviewError
from apps.products.models import (
    Product,
    ProductCategory,
    ProductTag,
)
from apps.products.models.category import UNCATEGORIZED_CATEGORY_CODE
from apps.products.services.product_excel_template_service import (
    PRODUCT_EXCEL_FIELDS,
    PRODUCT_EXCEL_RELATION_SEPARATOR,
    PRODUCT_EXCEL_TEMPLATE_TYPES,
    PRODUCT_EXCEL_TEMPLATE_VERSION,
)


PRODUCT_EXCEL_MAX_FILE_SIZE = 5 * 1024 * 1024
PRODUCT_EXCEL_MAX_UNCOMPRESSED_SIZE = 50 * 1024 * 1024
PRODUCT_EXCEL_MAX_ARCHIVE_MEMBERS = 1000
PRODUCT_EXCEL_MAX_DATA_ROWS = 1000
PRODUCT_EXCEL_SHEET_NAMES = ["商品数据", "填写说明", "模板信息"]
PRODUCT_EXCEL_ENTITY = "internal_product"

TEXT_FIELD_LIMITS = {
    "sku": 100,
    "name_zh": 200,
    "name_en": 200,
    "description_zh": None,
    "description_en": None,
    "purchase_currency": 3,
    "reference_currency": 3,
    "purchase_url": 500,
    "contact_phone": 50,
    "purchase_notes": None,
}
DECIMAL_FIELD_RULES = {
    "length_cm": (10, 2),
    "width_cm": (10, 2),
    "height_cm": (10, 2),
    "weight_g": (12, 2),
    "purchase_cost": (14, 4),
    "reference_price": (14, 4),
}
SENSITIVE_FIELD_CODES = {
    field.code for field in PRODUCT_EXCEL_FIELDS if field.sensitive
}
UPDATE_ORDINARY_FIELD_CODES = {
    "name_zh",
    "name_en",
    "description_zh",
    "description_en",
    "length_cm",
    "width_cm",
    "height_cm",
    "weight_g",
}


def preview_product_excel(uploaded_file, *, can_update_sensitive):
    """解析商品模板并返回不产生任何数据写入的逐行预览。"""
    _validate_archive(uploaded_file)
    workbook = _load_workbook(uploaded_file)

    try:
        template_type = _validate_workbook_contract(workbook)
        raw_rows = _read_data_rows(workbook["商品数据"])
        if not raw_rows:
            raise ProductExcelPreviewError(
                "商品数据工作表没有可预览的数据。",
                code="product_excel_data_empty",
            )

        context = _build_validation_context(raw_rows)
        rows = _validate_rows(
            raw_rows,
            template_type=template_type,
            context=context,
            can_update_sensitive=can_update_sensitive,
        )
    finally:
        workbook.close()

    valid_count = sum(row["result"] == "valid" for row in rows)
    invalid_count = len(rows) - valid_count
    return {
        "template_version": PRODUCT_EXCEL_TEMPLATE_VERSION,
        "template_type": template_type,
        "total_count": len(rows),
        "valid_count": valid_count,
        "invalid_count": invalid_count,
        "can_import": invalid_count == 0,
        "rows": rows,
    }


def _validate_archive(uploaded_file):
    """限制压缩包展开规模并拒绝损坏或加密的伪 xlsx。"""
    if getattr(uploaded_file, "size", 0) > PRODUCT_EXCEL_MAX_FILE_SIZE:
        raise ProductExcelPreviewError(
            "商品 Excel 文件不能超过 5 MB。",
            code="product_excel_file_too_large",
        )

    uploaded_file.seek(0)
    try:
        with ZipFile(uploaded_file) as archive:
            members = archive.infolist()
            if len(members) > PRODUCT_EXCEL_MAX_ARCHIVE_MEMBERS:
                raise ProductExcelPreviewError(
                    "商品 Excel 文件包含过多内部文件。",
                    code="product_excel_archive_too_large",
                )

            if any(member.flag_bits & 0x1 for member in members):
                raise ProductExcelPreviewError(
                    "不支持加密的商品 Excel 文件。",
                    code="product_excel_encrypted",
                )

            total_size = sum(member.file_size for member in members)
            if total_size > PRODUCT_EXCEL_MAX_UNCOMPRESSED_SIZE:
                raise ProductExcelPreviewError(
                    "商品 Excel 文件解压后不能超过 50 MB。",
                    code="product_excel_archive_too_large",
                )
    except BadZipFile as exc:
        raise ProductExcelPreviewError(
            "商品 Excel 文件已损坏或不是有效的 xlsx 文件。",
            code="product_excel_invalid_file",
        ) from exc
    finally:
        uploaded_file.seek(0)


def _load_workbook(uploaded_file):
    """以只读方式加载工作簿，禁止读取外部工作簿链接。"""
    try:
        workbook = load_workbook(
            uploaded_file,
            read_only=True,
            data_only=False,
            keep_links=False,
        )
    except (
        BadZipFile,
        InvalidFileException,
        KeyError,
        OSError,
        ParseError,
        ValueError,
    ) as exc:
        uploaded_file.seek(0)
        raise ProductExcelPreviewError(
            "商品 Excel 文件无法解析。",
            code="product_excel_invalid_file",
        ) from exc

    return workbook


def _validate_workbook_contract(workbook):
    """校验工作表、模板元数据和字段顺序。"""
    if workbook.sheetnames != PRODUCT_EXCEL_SHEET_NAMES:
        raise ProductExcelPreviewError(
            "商品 Excel 工作表结构与当前模板不一致。",
            code="product_excel_sheet_mismatch",
        )

    metadata = {
        row[0].value: row[1].value
        for row in workbook["模板信息"].iter_rows()
        if row[0].value is not None
    }
    expected_metadata = {
        "template_version": PRODUCT_EXCEL_TEMPLATE_VERSION,
        "entity": PRODUCT_EXCEL_ENTITY,
        "relation_separator": PRODUCT_EXCEL_RELATION_SEPARATOR,
        "max_data_rows": PRODUCT_EXCEL_MAX_DATA_ROWS,
        "max_file_size_mb": 5,
    }
    for key, expected_value in expected_metadata.items():
        if metadata.get(key) != expected_value:
            raise ProductExcelPreviewError(
                "商品 Excel 模板版本或元数据与当前接口不一致。",
                code="product_excel_metadata_mismatch",
            )

    template_type = metadata.get("template_type")
    if template_type not in PRODUCT_EXCEL_TEMPLATE_TYPES:
        raise ProductExcelPreviewError(
            "商品 Excel 模板类型无效。",
            code="product_excel_template_type_invalid",
        )

    field_codes = [field.code for field in PRODUCT_EXCEL_FIELDS]
    actual_codes = [
        cell.value for cell in workbook["商品数据"][1]
    ]
    if actual_codes != field_codes:
        raise ProductExcelPreviewError(
            "商品数据字段编码或顺序与当前模板不一致。",
            code="product_excel_header_mismatch",
        )

    return template_type


def _read_data_rows(sheet):
    """读取非空数据行并保留公式字段供逐行拒绝。"""
    if sheet.max_row - 1 > PRODUCT_EXCEL_MAX_DATA_ROWS:
        raise ProductExcelPreviewError(
            "商品 Excel 数据不能超过 1000 行。",
            code="product_excel_row_limit_exceeded",
        )

    field_codes = [field.code for field in PRODUCT_EXCEL_FIELDS]
    rows = []
    for row_number, cells in enumerate(
        sheet.iter_rows(min_row=2, max_col=len(field_codes)),
        start=2,
    ):
        values = [cell.value for cell in cells]
        if all(_is_blank(value) for value in values):
            continue

        rows.append(
            {
                "row_number": row_number,
                "values": dict(zip(field_codes, values)),
                "formula_fields": {
                    field_code
                    for field_code, cell in zip(field_codes, cells)
                    if cell.data_type == "f"
                },
            }
        )

    return rows


def _build_validation_context(raw_rows):
    """一次查询预览所需商品、分类、标签和图片，避免逐行查询。"""
    sku_values = {
        str(row["values"]["sku"]).strip().lower()
        for row in raw_rows
        if not _is_blank(row["values"]["sku"])
    }
    products = Product.objects.annotate(
        sku_lower=Lower("sku"),
    ).filter(
        sku_lower__in=sku_values,
    ).select_related(
        "sensitive_info",
    ).prefetch_related(
        "category_relations",
        "tag_relations",
        "image_relations",
    )
    product_map = {
        product.sku.lower(): product
        for product in products
        if product.sku
    }

    category_map = {
        category.name.casefold(): category
        for category in ProductCategory.objects.all()
    }
    tag_map = {
        tag.name.casefold(): tag
        for tag in ProductTag.objects.all()
    }
    image_ids = set()
    for row in raw_rows:
        parsed_ids, _ = _parse_id_list(row["values"]["image_asset_ids"])
        image_ids.update(parsed_ids)

    image_map = {
        image.pk: image
        for image in ImageAsset.objects.filter(pk__in=image_ids)
    }
    uncategorized = ProductCategory.objects.filter(
        code=UNCATEGORIZED_CATEGORY_CODE,
        is_system=True,
        is_active=True,
    ).first()

    return {
        "products": product_map,
        "categories": category_map,
        "tags": tag_map,
        "images": image_map,
        "uncategorized": uncategorized,
    }


def _validate_rows(
    raw_rows,
    *,
    template_type,
    context,
    can_update_sensitive,
):
    """按模板类型校验每行并生成稳定预览结构。"""
    seen_skus = set()
    rows = []
    for raw_row in raw_rows:
        row = _validate_row(
            raw_row,
            template_type=template_type,
            context=context,
            can_update_sensitive=can_update_sensitive,
            seen_skus=seen_skus,
        )
        rows.append(row)

    return rows


def _validate_row(
    raw_row,
    *,
    template_type,
    context,
    can_update_sensitive,
    seen_skus,
):
    """校验一行普通字段、关系、敏感字段和商品定位。"""
    values = raw_row["values"]
    errors = []
    normalized = {}

    for field_code in sorted(raw_row["formula_fields"]):
        _add_error(
            errors,
            field_code,
            "formula_not_allowed",
            "商品 Excel 不允许使用公式。",
        )

    for field_code, max_length in TEXT_FIELD_LIMITS.items():
        value = values[field_code]
        if _is_blank(value):
            continue
        text_value = _parse_text(
            value,
            field_code=field_code,
            max_length=max_length,
            errors=errors,
        )
        if text_value is not None:
            normalized[field_code] = text_value

    sku = normalized.get("sku")
    sku_key = sku.lower() if sku else ""
    product = context["products"].get(sku_key)
    if template_type == "update" and not sku:
        _add_error(
            errors,
            "sku",
            "required",
            "更新模板必须填写 SKU。",
        )
    elif sku_key:
        if sku_key in seen_skus:
            _add_error(
                errors,
                "sku",
                "duplicate_in_file",
                "同一个 SKU 不能在文件中重复出现。",
            )
        else:
            seen_skus.add(sku_key)

        if template_type == "create" and product:
            _add_error(
                errors,
                "sku",
                "already_exists",
                "这个 SKU 已经存在。",
            )
        if template_type == "update" and not product:
            _add_error(
                errors,
                "sku",
                "not_found",
                "没有找到这个 SKU 对应的商品。",
            )

    for field_code, (max_digits, decimal_places) in (
        DECIMAL_FIELD_RULES.items()
    ):
        value = values[field_code]
        if _is_blank(value):
            continue
        decimal_value = _parse_positive_decimal(
            value,
            field_code=field_code,
            max_digits=max_digits,
            decimal_places=decimal_places,
            errors=errors,
        )
        if decimal_value is not None:
            normalized[field_code] = str(decimal_value)

    for field_code in ("purchase_currency", "reference_currency"):
        if field_code not in normalized:
            continue
        currency = normalized[field_code].upper()
        if (
            len(currency) != 3
            or not currency.isascii()
            or not currency.isalpha()
        ):
            _add_error(
                errors,
                field_code,
                "invalid_currency",
                "币种必须是三个英文字母。",
            )
        else:
            normalized[field_code] = currency

    if "purchase_url" in normalized:
        try:
            URLValidator()(normalized["purchase_url"])
        except DjangoValidationError:
            _add_error(
                errors,
                "purchase_url",
                "invalid_url",
                "采购链接格式不正确。",
            )

    _validate_named_relations(
        values,
        normalized,
        errors,
        template_type=template_type,
        context=context,
    )
    _validate_images(
        values,
        normalized,
        errors,
        context=context,
    )
    _validate_sensitive_fields(
        values,
        normalized,
        errors,
        product=product,
        template_type=template_type,
        can_update_sensitive=can_update_sensitive,
    )
    changed_fields = []
    if template_type == "update":
        if product is not None and not errors:
            changed_fields = _get_update_changed_fields(
                product,
                normalized,
            )
            if not changed_fields:
                _add_error(
                    errors,
                    "row",
                    "no_changes",
                    "更新内容与商品现有数据一致，没有实际变化。",
                )
        elif set(normalized) <= {"sku"}:
            _add_error(
                errors,
                "row",
                "no_changes",
                "更新模板每行除 SKU 外至少填写一个要修改的字段。",
            )

    result = {
        "row_number": raw_row["row_number"],
        "result": "invalid" if errors else "valid",
        "product_id": product.pk if product else None,
        "data": normalized,
        "errors": errors,
    }
    if template_type == "update":
        result["changed_fields"] = changed_fields

    return result


def _get_update_changed_fields(product, normalized):
    """按模板字段顺序返回与当前商品相比真正变化的字段。"""
    changed_fields = set()
    for field_code in UPDATE_ORDINARY_FIELD_CODES:
        if field_code not in normalized:
            continue

        value = normalized[field_code]
        if field_code in DECIMAL_FIELD_RULES:
            value = Decimal(value)
        if getattr(product, field_code) != value:
            changed_fields.add(field_code)

    if "category_ids" in normalized:
        current_ids = [
            relation.category_id
            for relation in sorted(
                product.category_relations.all(),
                key=lambda relation: (relation.sort_order, relation.pk),
            )
        ]
        if current_ids != normalized["category_ids"]:
            changed_fields.add("category_names")

    if "tag_ids" in normalized:
        current_ids = {
            relation.tag_id for relation in product.tag_relations.all()
        }
        if current_ids != set(normalized["tag_ids"]):
            changed_fields.add("tag_names")

    if "image_asset_ids" in normalized:
        current_ids = [
            relation.image_asset_id
            for relation in sorted(
                product.image_relations.all(),
                key=lambda relation: (relation.sort_order, relation.pk),
            )
        ]
        if current_ids != normalized["image_asset_ids"]:
            changed_fields.add("image_asset_ids")

    try:
        sensitive_info = product.sensitive_info
    except ObjectDoesNotExist:
        sensitive_info = None
    for field_code in SENSITIVE_FIELD_CODES:
        if field_code not in normalized:
            continue

        value = normalized[field_code]
        if field_code in DECIMAL_FIELD_RULES:
            value = Decimal(value)
        current_value = (
            getattr(sensitive_info, field_code)
            if sensitive_info is not None
            else None if field_code in DECIMAL_FIELD_RULES else ""
        )
        if current_value != value:
            changed_fields.add(field_code)

    return [
        field.code
        for field in PRODUCT_EXCEL_FIELDS
        if field.code in changed_fields
    ]


def _validate_named_relations(
    values,
    normalized,
    errors,
    *,
    template_type,
    context,
):
    """解析并校验分类和标签精确名称。"""
    relation_config = (
        (
            "category_names",
            "categories",
            "category_ids",
            "商品分类",
        ),
        ("tag_names", "tags", "tag_ids", "商品标签"),
    )
    for field_code, context_key, id_key, label in relation_config:
        value = values[field_code]
        if _is_blank(value):
            if field_code == "category_names" and template_type == "create":
                category = context["uncategorized"]
                if category is None:
                    _add_error(
                        errors,
                        field_code,
                        "uncategorized_unavailable",
                        "系统“未分类”不存在或已失效。",
                    )
                else:
                    normalized[field_code] = [category.name]
                    normalized[id_key] = [category.pk]
            continue

        names, parse_error = _parse_name_list(value)
        if parse_error:
            _add_error(
                errors,
                field_code,
                "invalid_list",
                f"{label}名称列表格式不正确或存在重复值。",
            )
            continue

        objects = []
        for name in names:
            obj = context[context_key].get(name.casefold())
            unavailable = (
                obj is None
                or not obj.is_active
                or (
                    field_code == "category_names"
                    and obj.is_system
                )
            )
            if unavailable:
                _add_error(
                    errors,
                    field_code,
                    "unavailable",
                    f"{label}“{name}”不存在、已停用或不可选择。",
                )
                continue
            objects.append(obj)

        if len(objects) == len(names):
            normalized[field_code] = [obj.name for obj in objects]
            normalized[id_key] = [obj.pk for obj in objects]


def _validate_images(
    values,
    normalized,
    errors,
    *,
    context,
):
    """解析图片 ID 并确认所有资源已经存在。"""
    value = values["image_asset_ids"]
    if _is_blank(value):
        return

    image_ids, parse_error = _parse_id_list(value)
    if parse_error:
        _add_error(
            errors,
            "image_asset_ids",
            "invalid_list",
            "图片资源 ID 必须是用 | 分隔的不重复正整数。",
        )
        return

    missing_ids = [
        image_id
        for image_id in image_ids
        if image_id not in context["images"]
    ]
    if missing_ids:
        _add_error(
            errors,
            "image_asset_ids",
            "not_found",
            f"图片资源不存在：{missing_ids}。",
        )
        return

    normalized["image_asset_ids"] = image_ids


def _validate_sensitive_fields(
    values,
    normalized,
    errors,
    *,
    product,
    template_type,
    can_update_sensitive,
):
    """检查敏感权限和金额币种最终配对关系。"""
    submitted_fields = {
        field_code
        for field_code in SENSITIVE_FIELD_CODES
        if not _is_blank(values[field_code])
    }
    if not submitted_fields:
        return

    if not can_update_sensitive:
        _add_error(
            errors,
            "sensitive_fields",
            "permission_required",
            "填写商品敏感字段需要 products.update_sensitive 权限。",
        )

    current = None
    if template_type == "update" and product is not None:
        try:
            current = product.sensitive_info
        except ObjectDoesNotExist:
            current = None

    pairs = (
        ("purchase_cost", "purchase_currency"),
        ("reference_price", "reference_currency"),
    )
    for amount_field, currency_field in pairs:
        amount = normalized.get(
            amount_field,
            getattr(current, amount_field, None),
        )
        currency = normalized.get(
            currency_field,
            getattr(current, currency_field, ""),
        )
        if (amount is None) != (not currency):
            _add_error(
                errors,
                currency_field,
                "pair_required",
                "金额和币种必须同时填写或在原数据中同时存在。",
            )


def _parse_text(value, *, field_code, max_length, errors):
    """把普通单元格转换为去除两侧空白的文本。"""
    if isinstance(value, (bool, date, datetime)):
        _add_error(
            errors,
            field_code,
            "invalid_type",
            "字段值类型不正确。",
        )
        return None

    text_value = str(value).strip()
    if max_length is not None and len(text_value) > max_length:
        _add_error(
            errors,
            field_code,
            "max_length",
            f"字段不能超过 {max_length} 个字符。",
        )
        return None

    return text_value


def _parse_positive_decimal(
    value,
    *,
    field_code,
    max_digits,
    decimal_places,
    errors,
):
    """解析有限正数并检查总位数和小数位数。"""
    if isinstance(value, bool):
        decimal_value = None
    else:
        try:
            decimal_value = Decimal(str(value).strip())
        except (InvalidOperation, ValueError):
            decimal_value = None

    if decimal_value is None or not decimal_value.is_finite():
        _add_error(
            errors,
            field_code,
            "invalid_decimal",
            "字段必须是有效数字。",
        )
        return None

    if decimal_value <= 0:
        _add_error(
            errors,
            field_code,
            "min_value",
            "字段必须大于 0。",
        )
        return None

    _, digits, exponent = decimal_value.as_tuple()
    decimal_count = max(-exponent, 0)
    integer_count = max(len(digits) - decimal_count, 0)
    if decimal_count > decimal_places:
        _add_error(
            errors,
            field_code,
            "max_decimal_places",
            f"字段最多保留 {decimal_places} 位小数。",
        )
        return None

    if integer_count + decimal_count > max_digits:
        _add_error(
            errors,
            field_code,
            "max_digits",
            f"字段最多包含 {max_digits} 位数字。",
        )
        return None

    return decimal_value


def _parse_name_list(value):
    """解析不允许空项和重复项的关系名称列表。"""
    if not isinstance(value, str):
        return [], True

    names = [
        item.strip()
        for item in value.split(PRODUCT_EXCEL_RELATION_SEPARATOR)
    ]
    keys = [name.casefold() for name in names]
    if not names or any(not name for name in names):
        return [], True
    if len(keys) != len(set(keys)):
        return [], True

    return names, False


def _parse_id_list(value):
    """解析不允许重复的正整数资源 ID 列表。"""
    if _is_blank(value):
        return [], False

    raw_items = (
        value.split(PRODUCT_EXCEL_RELATION_SEPARATOR)
        if isinstance(value, str)
        else [value]
    )
    image_ids = []
    try:
        for raw_item in raw_items:
            text = str(raw_item).strip()
            if not text or "." in text:
                return [], True
            image_id = int(text)
            if image_id <= 0:
                return [], True
            image_ids.append(image_id)
    except (TypeError, ValueError):
        return [], True

    if len(image_ids) != len(set(image_ids)):
        return [], True

    return image_ids, False


def _add_error(errors, field, code, message):
    """追加稳定字段、编码和中文消息组成的行错误。"""
    errors.append(
        {
            "field": field,
            "code": code,
            "message": message,
        }
    )


def _is_blank(value):
    """Excel 空单元格或只含空白字符的文本都视为空白。"""
    return value is None or (
        isinstance(value, str) and not value.strip()
    )
