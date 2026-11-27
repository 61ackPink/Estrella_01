"""
-*- coding: utf-8 -*-
@File  : test_readers.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : Excel 公共安全解析、契约校验和写出测试
"""

from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase
from openpyxl import Workbook, load_workbook

from common.excel import (
    ExcelFileError,
    ExcelFileLimits,
    ExcelWorkbookContract,
    open_validated_workbook,
    read_worksheet_rows,
    serialize_workbook,
    validate_uploaded_excel_file,
)


TEST_LIMITS = ExcelFileLimits(
    max_file_size=1024 * 1024,
    max_uncompressed_size=5 * 1024 * 1024,
    max_archive_members=100,
    max_data_rows=2,
)
TEST_CONTRACT = ExcelWorkbookContract(
    sheet_names=("数据", "说明", "元数据"),
    data_sheet_name="数据",
    metadata_sheet_name="元数据",
    field_codes=("sku", "name"),
    expected_metadata={
        "template_version": "test-v1",
        "entity": "test_entity",
    },
    allowed_template_types=frozenset({"create", "update"}),
)


class ExcelUploadValidationTests(SimpleTestCase):
    """验证公共上传文件基础限制。"""

    def test_validate_uploaded_excel_file_accepts_xlsx(self):
        """合法扩展名、非空和大小限制通过后返回原文件。"""
        uploaded_file = _uploaded_file(b"xlsx", name="DATA.XLSX")

        result = validate_uploaded_excel_file(
            uploaded_file,
            max_file_size=10,
        )

        self.assertIs(result, uploaded_file)

    def test_validate_uploaded_excel_file_returns_stable_error_codes(self):
        """扩展名、空文件和超限分别返回稳定公共编码。"""
        cases = (
            (_uploaded_file(b"data", name="data.xls"), 10),
            (_uploaded_file(b"", name="data.xlsx"), 10),
            (_uploaded_file(b"large", name="data.xlsx"), 2),
        )
        expected_codes = (
            "excel_extension_invalid",
            "excel_empty_file",
            "excel_file_too_large",
        )

        for (uploaded_file, max_file_size), expected_code in zip(
            cases,
            expected_codes,
        ):
            with self.subTest(expected_code=expected_code):
                with self.assertRaises(ExcelFileError) as caught:
                    validate_uploaded_excel_file(
                        uploaded_file,
                        max_file_size=max_file_size,
                    )
                self.assertEqual(caught.exception.code, expected_code)


class ExcelWorkbookReaderTests(SimpleTestCase):
    """验证公共 xlsx 安全打开、契约校验和数据读取。"""

    def test_open_valid_workbook_reads_rows_and_restores_position(self):
        """合法文件返回元数据、公式标记，并恢复上传流位置。"""
        uploaded_file = _uploaded_file(
            _build_workbook_bytes(rows=(("SKU-1", "=1+1"),)),
        )
        uploaded_file.seek(3)

        with open_validated_workbook(
            uploaded_file,
            limits=TEST_LIMITS,
            contract=TEST_CONTRACT,
        ) as (workbook, info):
            rows = read_worksheet_rows(
                workbook[TEST_CONTRACT.data_sheet_name],
                field_codes=TEST_CONTRACT.field_codes,
                max_data_rows=TEST_LIMITS.max_data_rows,
            )

            self.assertEqual(info.template_type, "create")
            self.assertEqual(info.metadata["entity"], "test_entity")
            self.assertEqual(rows[0]["row_number"], 2)
            self.assertEqual(rows[0]["values"]["sku"], "SKU-1")
            self.assertEqual(rows[0]["formula_fields"], {"name"})

        self.assertEqual(uploaded_file.tell(), 3)

    def test_open_workbook_rejects_invalid_archive_and_archive_limits(self):
        """损坏文件、成员数量和解压规模限制返回稳定编码。"""
        valid_file = _uploaded_file(_build_workbook_bytes())
        cases = (
            (
                _uploaded_file(b"not-a-zip"),
                TEST_LIMITS,
                "excel_invalid_archive",
            ),
            (
                valid_file,
                ExcelFileLimits(1024 * 1024, 5 * 1024 * 1024, 1, 2),
                "excel_archive_member_limit_exceeded",
            ),
            (
                _uploaded_file(_build_workbook_bytes()),
                ExcelFileLimits(1024 * 1024, 1, 100, 2),
                "excel_archive_size_limit_exceeded",
            ),
        )

        for uploaded_file, limits, expected_code in cases:
            with self.subTest(expected_code=expected_code):
                with self.assertRaises(ExcelFileError) as caught:
                    with open_validated_workbook(
                        uploaded_file,
                        limits=limits,
                        contract=TEST_CONTRACT,
                    ):
                        pass
                self.assertEqual(caught.exception.code, expected_code)

    def test_open_workbook_rejects_contract_mismatches(self):
        """工作表、元数据、类型和表头不匹配时返回稳定编码。"""
        cases = (
            ({"data_sheet_name": "其他数据"}, "excel_sheet_mismatch"),
            (
                {"metadata": {"template_version": "old-v1"}},
                "excel_metadata_mismatch",
            ),
            (
                {"metadata": {"template_type": "delete"}},
                "excel_template_type_invalid",
            ),
            ({"field_codes": ("name", "sku")}, "excel_header_mismatch"),
        )

        for options, expected_code in cases:
            with self.subTest(expected_code=expected_code):
                uploaded_file = _uploaded_file(
                    _build_workbook_bytes(**options),
                )
                with self.assertRaises(ExcelFileError) as caught:
                    with open_validated_workbook(
                        uploaded_file,
                        limits=TEST_LIMITS,
                        contract=TEST_CONTRACT,
                    ):
                        pass
                self.assertEqual(caught.exception.code, expected_code)

    def test_read_worksheet_rows_rejects_row_limit(self):
        """数据区超过配置行数时返回稳定公共编码。"""
        uploaded_file = _uploaded_file(
            _build_workbook_bytes(
                rows=(("SKU-1", "一"), ("SKU-2", "二")),
            ),
        )

        with open_validated_workbook(
            uploaded_file,
            limits=TEST_LIMITS,
            contract=TEST_CONTRACT,
        ) as (workbook, _):
            with self.assertRaises(ExcelFileError) as caught:
                read_worksheet_rows(
                    workbook[TEST_CONTRACT.data_sheet_name],
                    field_codes=TEST_CONTRACT.field_codes,
                    max_data_rows=1,
                )

        self.assertEqual(
            caught.exception.code,
            "excel_row_limit_exceeded",
        )


class ExcelWorkbookWriterTests(SimpleTestCase):
    """验证公共工作簿二进制写出能力。"""

    def test_serialize_workbook_returns_readable_xlsx(self):
        """工作簿写出结果可由 openpyxl 重新读取。"""
        workbook = Workbook()
        workbook.active["A1"] = "Estrella"

        content = serialize_workbook(workbook)

        loaded = load_workbook(BytesIO(content), read_only=True)
        try:
            self.assertEqual(loaded.active["A1"].value, "Estrella")
        finally:
            loaded.close()


def _uploaded_file(content, *, name="data.xlsx"):
    """构造带稳定名称和内容类型的内存上传文件。"""
    return SimpleUploadedFile(
        name,
        content,
        content_type=(
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet"
        ),
    )


def _build_workbook_bytes(
    *,
    data_sheet_name="数据",
    field_codes=("sku", "name"),
    metadata=None,
    rows=(),
):
    """按公共测试契约生成可定制的 xlsx 二进制。"""
    workbook = Workbook()
    data_sheet = workbook.active
    data_sheet.title = data_sheet_name
    data_sheet.append(field_codes)
    for row in rows:
        data_sheet.append(row)

    workbook.create_sheet("说明")
    metadata_sheet = workbook.create_sheet("元数据")
    values = {
        "template_version": "test-v1",
        "template_type": "create",
        "entity": "test_entity",
    }
    values.update(metadata or {})
    for key, value in values.items():
        metadata_sheet.append((key, value))
    metadata_sheet.sheet_state = "hidden"

    return serialize_workbook(workbook)
