"""
-*- coding: utf-8 -*-
@File  : product_excel_template_service.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品 Excel 新增和更新模板生成服务
"""

from dataclasses import dataclass
from io import BytesIO

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter


PRODUCT_EXCEL_TEMPLATE_VERSION = "product-internal-v1"
PRODUCT_EXCEL_RELATION_SEPARATOR = "|"
PRODUCT_EXCEL_TEMPLATE_TYPES = {"create", "update"}


@dataclass(frozen=True)
class ProductExcelField:
    """描述一个稳定的商品 Excel 字段。"""

    code: str
    name: str
    value_format: str
    create_behavior: str
    update_behavior: str
    description: str
    sensitive: bool = False


PRODUCT_EXCEL_FIELDS = (
    ProductExcelField(
        "sku",
        "内部 SKU",
        "最长 100 个字符；不区分大小写唯一",
        "可选；空值按无 SKU 草稿创建",
        "必填；仅用于定位商品，不会修改 SKU",
        "创建后固定为草稿；更新模板第一版不支持批量修改 SKU。",
    ),
    ProductExcelField(
        "name_zh",
        "中文名称",
        "最长 200 个字符",
        "可选",
        "空白保留原值",
        "商品中文名称。",
    ),
    ProductExcelField(
        "name_en",
        "英文名称",
        "最长 200 个字符",
        "可选",
        "空白保留原值",
        "商品英文名称。",
    ),
    ProductExcelField(
        "description_zh",
        "中文描述",
        "文本",
        "可选",
        "空白保留原值",
        "商品中文描述。",
    ),
    ProductExcelField(
        "description_en",
        "英文描述",
        "文本",
        "可选",
        "空白保留原值",
        "商品英文描述。",
    ),
    ProductExcelField(
        "length_cm",
        "长度（cm）",
        "大于 0，最多 2 位小数",
        "可选",
        "空白保留原值",
        "商品包装长度，单位为厘米。",
    ),
    ProductExcelField(
        "width_cm",
        "宽度（cm）",
        "大于 0，最多 2 位小数",
        "可选",
        "空白保留原值",
        "商品包装宽度，单位为厘米。",
    ),
    ProductExcelField(
        "height_cm",
        "高度（cm）",
        "大于 0，最多 2 位小数",
        "可选",
        "空白保留原值",
        "商品包装高度，单位为厘米。",
    ),
    ProductExcelField(
        "weight_g",
        "重量（g）",
        "大于 0，最多 2 位小数",
        "可选",
        "空白保留原值",
        "商品包装重量，单位为克。",
    ),
    ProductExcelField(
        "category_names",
        "分类名称",
        "多个精确名称使用 | 分隔",
        "可选；空白时自动归入“未分类”",
        "空白保留原分类",
        "只匹配已有、启用且非系统分类；第一项作为主分类。",
    ),
    ProductExcelField(
        "tag_names",
        "标签名称",
        "多个精确名称使用 | 分隔",
        "可选",
        "空白保留原标签",
        "只匹配已有且启用的标签。",
    ),
    ProductExcelField(
        "image_asset_ids",
        "图片资源 ID",
        "多个正整数 ID 使用 | 分隔",
        "可选",
        "空白保留原图片",
        "只能引用已有图片资源；第一项作为主图，不支持外部图片地址。",
    ),
    ProductExcelField(
        "purchase_cost",
        "采购成本",
        "大于 0，最多 4 位小数；与采购币种成对填写",
        "可选",
        "空白保留原值",
        "商品敏感资料。",
        True,
    ),
    ProductExcelField(
        "purchase_currency",
        "采购币种",
        "3 位英文字母，例如 CNY",
        "可选",
        "空白保留原值",
        "商品敏感资料；与采购成本成对填写。",
        True,
    ),
    ProductExcelField(
        "reference_price",
        "参考售价",
        "大于 0，最多 4 位小数；与售价币种成对填写",
        "可选",
        "空白保留原值",
        "商品敏感资料。",
        True,
    ),
    ProductExcelField(
        "reference_currency",
        "参考售价币种",
        "3 位英文字母，例如 USD",
        "可选",
        "空白保留原值",
        "商品敏感资料；与参考售价成对填写。",
        True,
    ),
    ProductExcelField(
        "purchase_url",
        "采购链接",
        "合法 URL，最长 500 个字符",
        "可选",
        "空白保留原值",
        "商品敏感资料。",
        True,
    ),
    ProductExcelField(
        "contact_phone",
        "联系电话",
        "最长 50 个字符",
        "可选",
        "空白保留原值",
        "商品敏感资料。",
        True,
    ),
    ProductExcelField(
        "purchase_notes",
        "采购备注",
        "文本",
        "可选",
        "空白保留原值",
        "商品敏感资料。",
        True,
    ),
)


def build_product_excel_template(template_type):
    """生成指定类型的商品 Excel 模板二进制内容。"""
    if template_type not in PRODUCT_EXCEL_TEMPLATE_TYPES:
        raise ValueError("不支持的商品 Excel 模板类型。")

    workbook = Workbook()
    data_sheet = workbook.active
    data_sheet.title = "商品数据"
    _build_data_sheet(data_sheet, template_type)
    _build_instruction_sheet(workbook, template_type)
    _build_metadata_sheet(workbook, template_type)

    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def get_product_excel_template_filename(template_type):
    """返回稳定且仅包含 ASCII 的下载文件名。"""
    if template_type not in PRODUCT_EXCEL_TEMPLATE_TYPES:
        raise ValueError("不支持的商品 Excel 模板类型。")

    return f"product-{template_type}-template-v1.xlsx"


def _build_data_sheet(sheet, template_type):
    """创建机器可稳定识别的商品数据工作表。"""
    header_fill = PatternFill("solid", fgColor="1F4E78")
    header_font = Font(color="FFFFFF", bold=True)
    sheet.freeze_panes = "A2"
    last_column = get_column_letter(len(PRODUCT_EXCEL_FIELDS))
    sheet.auto_filter.ref = f"A1:{last_column}1"
    sheet.row_dimensions[1].height = 30

    for column_index, field in enumerate(PRODUCT_EXCEL_FIELDS, start=1):
        cell = sheet.cell(row=1, column=column_index, value=field.code)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
        behavior = (
            field.create_behavior
            if template_type == "create"
            else field.update_behavior
        )
        permission = (
            "需额外拥有 products.update_sensitive 权限。"
            if field.sensitive
            else ""
        )
        cell.comment = Comment(
            f"{field.name}\n{behavior}\n{field.value_format}\n"
            f"{permission}{field.description}",
            "Estrella",
        )
        sheet.column_dimensions[get_column_letter(column_index)].width = max(
            15,
            min(len(field.code) + 4, 24),
        )


def _build_instruction_sheet(workbook, template_type):
    """创建面向填写人员的字段说明工作表。"""
    sheet = workbook.create_sheet("填写说明")
    sheet.append(
        [
            "字段编码",
            "中文名称",
            "本模板填写规则",
            "格式与约束",
            "权限要求",
            "说明",
        ]
    )
    for field in PRODUCT_EXCEL_FIELDS:
        behavior = (
            field.create_behavior
            if template_type == "create"
            else field.update_behavior
        )
        sheet.append(
            [
                field.code,
                field.name,
                behavior,
                field.value_format,
                (
                    "products.update_sensitive"
                    if field.sensitive
                    else "products.import_excel"
                ),
                field.description,
            ]
        )

    for cell in sheet[1]:
        cell.fill = PatternFill("solid", fgColor="D9EAF7")
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal="center", vertical="center")
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = f"A1:F{sheet.max_row}"
    widths = (24, 20, 34, 40, 30, 56)
    for column_index, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(column_index)].width = width
    for row in sheet.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)


def _build_metadata_sheet(workbook, template_type):
    """创建供后续解析阶段校验的隐藏模板元数据。"""
    sheet = workbook.create_sheet("模板信息")
    metadata = (
        ("template_version", PRODUCT_EXCEL_TEMPLATE_VERSION),
        ("template_type", template_type),
        ("entity", "internal_product"),
        ("relation_separator", PRODUCT_EXCEL_RELATION_SEPARATOR),
        ("max_data_rows", 1000),
        ("max_file_size_mb", 5),
        ("required_permission", "products.import_excel"),
        ("sensitive_permission", "products.update_sensitive"),
    )
    for key, value in metadata:
        sheet.append([key, value])
    sheet.sheet_state = "hidden"
