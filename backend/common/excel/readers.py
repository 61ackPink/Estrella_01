"""
-*- coding: utf-8 -*-
@File  : readers.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : Excel 上传安全、工作簿契约和数据行读取
"""

from contextlib import contextmanager
from pathlib import Path
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile, ZipFile

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from common.excel.contracts import ExcelWorkbookInfo
from common.excel.exceptions import ExcelFileError


def validate_uploaded_excel_file(
    uploaded_file,
    *,
    max_file_size,
    allowed_extensions=(".xlsx",),
):
    """校验上传文件扩展名、非空和压缩文件大小。"""
    suffix = Path(uploaded_file.name).suffix.lower()
    if suffix not in allowed_extensions:
        raise ExcelFileError(
            "excel_extension_invalid",
            "Excel 文件扩展名不受支持。",
        )

    size = getattr(uploaded_file, "size", 0)
    if size <= 0:
        raise ExcelFileError(
            "excel_empty_file",
            "Excel 文件不能为空。",
        )

    if size > max_file_size:
        raise ExcelFileError(
            "excel_file_too_large",
            "Excel 文件超过大小限制。",
        )

    return uploaded_file


@contextmanager
def open_validated_workbook(uploaded_file, *, limits, contract):
    """安全打开并校验工作簿，退出上下文时关闭并恢复文件位置。"""
    original_position = _get_position(uploaded_file)
    workbook = None
    try:
        _validate_archive(uploaded_file, limits=limits)
        workbook = _load_workbook(uploaded_file)
        info = _validate_workbook_contract(workbook, contract=contract)
        yield workbook, info
    finally:
        if workbook is not None:
            workbook.close()
        _restore_position(uploaded_file, original_position)


def read_worksheet_rows(sheet, *, field_codes, max_data_rows):
    """读取非空数据行，并保留公式字段供业务层决定如何处理。"""
    if sheet.max_row - 1 > max_data_rows:
        raise ExcelFileError(
            "excel_row_limit_exceeded",
            "Excel 数据行数超过限制。",
        )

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


def _validate_archive(uploaded_file, *, limits):
    """限制压缩包展开规模并拒绝损坏或加密的伪 xlsx。"""
    if getattr(uploaded_file, "size", 0) > limits.max_file_size:
        raise ExcelFileError(
            "excel_file_too_large",
            "Excel 文件超过大小限制。",
        )

    uploaded_file.seek(0)
    try:
        with ZipFile(uploaded_file) as archive:
            members = archive.infolist()
            if len(members) > limits.max_archive_members:
                raise ExcelFileError(
                    "excel_archive_member_limit_exceeded",
                    "Excel 压缩包内部文件数量超过限制。",
                )

            if any(member.flag_bits & 0x1 for member in members):
                raise ExcelFileError(
                    "excel_encrypted",
                    "不支持加密的 Excel 文件。",
                )

            total_size = sum(member.file_size for member in members)
            if total_size > limits.max_uncompressed_size:
                raise ExcelFileError(
                    "excel_archive_size_limit_exceeded",
                    "Excel 文件解压后超过大小限制。",
                )
    except BadZipFile as exc:
        raise ExcelFileError(
            "excel_invalid_archive",
            "Excel 文件已损坏或不是有效的 xlsx 文件。",
        ) from exc
    finally:
        uploaded_file.seek(0)


def _load_workbook(uploaded_file):
    """以只读方式加载工作簿，并禁止读取外部工作簿链接。"""
    try:
        return load_workbook(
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
        raise ExcelFileError(
            "excel_workbook_unreadable",
            "Excel 工作簿无法解析。",
        ) from exc


def _validate_workbook_contract(workbook, *, contract):
    """校验工作表、元数据、模板类型和字段编码顺序。"""
    if tuple(workbook.sheetnames) != contract.sheet_names:
        raise ExcelFileError(
            "excel_sheet_mismatch",
            "Excel 工作表结构与接口契约不一致。",
        )

    metadata = {
        row[0].value: row[1].value
        for row in workbook[contract.metadata_sheet_name].iter_rows()
        if row[0].value is not None
    }
    for key, expected_value in contract.expected_metadata.items():
        if metadata.get(key) != expected_value:
            raise ExcelFileError(
                "excel_metadata_mismatch",
                "Excel 模板元数据与接口契约不一致。",
            )

    template_type = metadata.get(contract.template_type_key)
    if template_type not in contract.allowed_template_types:
        raise ExcelFileError(
            "excel_template_type_invalid",
            "Excel 模板类型无效。",
        )

    actual_codes = [
        cell.value
        for cell in workbook[contract.data_sheet_name][1]
    ]
    if tuple(actual_codes) != contract.field_codes:
        raise ExcelFileError(
            "excel_header_mismatch",
            "Excel 数据字段编码或顺序与接口契约不一致。",
        )

    return ExcelWorkbookInfo(
        template_type=template_type,
        metadata=metadata,
    )


def _get_position(uploaded_file):
    """尽力读取原始文件位置，兼容不支持 tell 的文件对象。"""
    try:
        return uploaded_file.tell()
    except (AttributeError, OSError):
        return 0


def _restore_position(uploaded_file, position):
    """尽力恢复文件位置，关闭阶段不能覆盖原始业务异常。"""
    try:
        uploaded_file.seek(position)
    except (AttributeError, OSError, ValueError):
        return


def _is_blank(value):
    """判断 Excel 单元格是否为空或只含空白。"""
    return value is None or (
        isinstance(value, str) and not value.strip()
    )
