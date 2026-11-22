"""
-*- coding: utf-8 -*-
@File  : test_17_product_excel_preview_api.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品 Excel 上传解析、逐行校验和只读预览接口测试
"""

from decimal import Decimal
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from openpyxl import load_workbook
from rest_framework import status
from rest_framework.test import APIClient

from apps.assets.models import ImageAsset
from apps.audit.models import OperationLog
from apps.products.models import (
    Product,
    ProductCategory,
    ProductSensitiveInfo,
    ProductTag,
)
from apps.products.services import build_product_excel_template
from apps.rbac.models import Permission, Role
from apps.users.models import User


class ProductExcelPreviewAPITests(TestCase):
    """商品 Excel 预览只校验和归一化数据，不执行导入。"""

    def setUp(self):
        self.client = APIClient()
        self.root_user = _create_user("ProductExcelPreviewRoot", is_root=True)
        self.client.force_authenticate(self.root_user)
        self.category = ProductCategory.objects.create(name="家居")
        self.tag = ProductTag.objects.create(name="热销")
        self.image = ImageAsset.objects.create(
            file="assets/images/excel-preview.jpg",
            original_filename="excel-preview.jpg",
            image_format=ImageAsset.Format.JPEG,
            mime_type="image/jpeg",
            file_size=100,
            width=10,
            height=10,
            uploaded_by=self.root_user,
        )

    def test_create_preview_normalizes_relations_and_sensitive_fields(self):
        """新增预览解析关系和敏感字段，但不创建商品或关系。"""
        upload = _build_upload(
            "create",
            [
                {
                    "sku": " SKU-EXCEL-001 ",
                    "name_zh": " 白色马克杯 ",
                    "length_cm": "10.20",
                    "category_names": "家居",
                    "tag_names": "热销",
                    "image_asset_ids": str(self.image.pk),
                    "purchase_cost": "12.5000",
                    "purchase_currency": "cny",
                }
            ],
        )

        response = self.client.post(
            "/api/products/excel/preview/",
            {"file": upload},
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["template_type"], "create")
        self.assertEqual(response.data["total_count"], 1)
        self.assertEqual(response.data["valid_count"], 1)
        self.assertEqual(response.data["invalid_count"], 0)
        self.assertTrue(response.data["can_import"])
        row = response.data["rows"][0]
        self.assertEqual(row["row_number"], 2)
        self.assertEqual(row["result"], "valid")
        self.assertIsNone(row["product_id"])
        self.assertEqual(row["data"]["sku"], "SKU-EXCEL-001")
        self.assertEqual(row["data"]["name_zh"], "白色马克杯")
        self.assertEqual(row["data"]["length_cm"], "10.20")
        self.assertEqual(row["data"]["category_ids"], [self.category.pk])
        self.assertEqual(row["data"]["tag_ids"], [self.tag.pk])
        self.assertEqual(
            row["data"]["image_asset_ids"],
            [self.image.pk],
        )
        self.assertEqual(row["data"]["purchase_currency"], "CNY")
        self.assertFalse(Product.objects.filter(sku="SKU-EXCEL-001").exists())
        self.assertFalse(OperationLog.objects.exists())

    def test_create_blank_category_previews_uncategorized_without_writes(self):
        """新增空分类预览为系统未分类，但数据库保持不变。"""
        before_count = Product.objects.count()
        upload = _build_upload(
            "create",
            [{"name_zh": "仅名称草稿"}],
        )

        response = self.client.post(
            "/api/products/excel/preview/",
            {"file": upload},
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        row = response.data["rows"][0]
        self.assertEqual(row["result"], "valid")
        self.assertEqual(row["data"]["category_names"], ["未分类"])
        self.assertEqual(Product.objects.count(), before_count)

    def test_update_preview_locates_product_and_merges_sensitive_pair(self):
        """更新预览以 SKU 定位，金额可复用原币种完成配对校验。"""
        product = Product.objects.create(sku="SKU-EXCEL-UPDATE")
        ProductSensitiveInfo.objects.create(
            product=product,
            purchase_cost=Decimal("10.0000"),
            purchase_currency="CNY",
        )
        upload = _build_upload(
            "update",
            [
                {
                    "sku": "sku-excel-update",
                    "name_en": "Updated Name",
                    "purchase_cost": "11.0000",
                }
            ],
        )

        response = self.client.post(
            "/api/products/excel/preview/",
            {"file": upload},
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        row = response.data["rows"][0]
        self.assertEqual(row["result"], "valid")
        self.assertEqual(row["product_id"], product.pk)
        self.assertEqual(row["data"]["purchase_cost"], "11.0000")
        self.assertNotIn("purchase_currency", row["data"])
        self.assertEqual(
            row["changed_fields"],
            ["name_en", "purchase_cost"],
        )
        product.refresh_from_db()
        self.assertEqual(product.name_en, "")
        self.assertEqual(
            product.sensitive_info.purchase_cost,
            Decimal("10.0000"),
        )

    def test_update_preview_rejects_values_equal_to_current_product(self):
        """更新内容与当前数据一致时不允许执行无效导入。"""
        Product.objects.create(
            sku="SKU-EXCEL-NO-CHANGE",
            name_zh="相同名称",
        )
        upload = _build_upload(
            "update",
            [
                {
                    "sku": "SKU-EXCEL-NO-CHANGE",
                    "name_zh": "相同名称",
                }
            ],
        )

        response = self.client.post(
            "/api/products/excel/preview/",
            {"file": upload},
            format="multipart",
        )

        row = response.data["rows"][0]
        self.assertEqual(row["result"], "invalid")
        self.assertEqual(row["changed_fields"], [])
        self.assertSetEqual(_error_codes(row), {"no_changes"})

    def test_mixed_rows_return_stable_errors_and_keep_original_order(self):
        """文件内重复、现存冲突和关系错误按原行号汇总。"""
        Product.objects.create(sku="SKU-EXISTS")
        upload = _build_upload(
            "create",
            [
                {"sku": "SKU-EXISTS", "name_zh": "现存冲突"},
                {"sku": "SKU-DUP", "category_names": "不存在分类"},
                {"sku": "sku-dup", "image_asset_ids": "999999"},
            ],
        )

        response = self.client.post(
            "/api/products/excel/preview/",
            {"file": upload},
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["valid_count"], 0)
        self.assertEqual(response.data["invalid_count"], 3)
        self.assertFalse(response.data["can_import"])
        rows = response.data["rows"]
        self.assertEqual([row["row_number"] for row in rows], [2, 3, 4])
        self.assertIn(
            "already_exists",
            {error["code"] for error in rows[0]["errors"]},
        )
        self.assertIn(
            "unavailable",
            {error["code"] for error in rows[1]["errors"]},
        )
        self.assertSetEqual(
            {error["code"] for error in rows[2]["errors"]},
            {"duplicate_in_file", "not_found"},
        )

    def test_update_requires_existing_unique_sku(self):
        """更新模板拒绝空 SKU、不存在 SKU 和文件内重复 SKU。"""
        Product.objects.create(sku="SKU-UPDATE-DUP")
        upload = _build_upload(
            "update",
            [
                {"name_zh": "缺少 SKU"},
                {"sku": "SKU-NOT-FOUND"},
                {"sku": "SKU-UPDATE-DUP", "name_zh": "第一次修改"},
                {"sku": "sku-update-dup", "name_en": "Duplicate"},
                {"sku": "SKU-UPDATE-DUP"},
            ],
        )

        response = self.client.post(
            "/api/products/excel/preview/",
            {"file": upload},
            format="multipart",
        )

        rows = response.data["rows"]
        self.assertIn("required", _error_codes(rows[0]))
        self.assertIn("not_found", _error_codes(rows[1]))
        self.assertEqual(rows[2]["result"], "valid")
        self.assertIn("duplicate_in_file", _error_codes(rows[3]))
        self.assertSetEqual(
            _error_codes(rows[4]),
            {"duplicate_in_file", "no_changes"},
        )

    def test_formula_invalid_values_and_sensitive_permission_are_row_errors(self):
        """公式、非法数值、错误列表和缺少敏感权限不会写入数据。"""
        import_permission = Permission.objects.create(
            name="导入商品 Excel",
            code="products.import_excel",
        )
        importer = _create_user_with_permissions(
            "PreviewImporter",
            "preview_importer",
            [import_permission],
        )
        self.client.force_authenticate(importer)
        upload = _build_upload(
            "create",
            [
                {
                    "name_zh": "=1+1",
                    "length_cm": "-1",
                    "tag_names": "热销|热销",
                    "purchase_cost": "10",
                    "purchase_currency": "CNY",
                }
            ],
            formula_fields={"name_zh"},
        )

        response = self.client.post(
            "/api/products/excel/preview/",
            {"file": upload},
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        codes = _error_codes(response.data["rows"][0])
        self.assertSetEqual(
            codes,
            {
                "formula_not_allowed",
                "min_value",
                "invalid_list",
                "permission_required",
            },
        )

    def test_import_permission_is_required_for_preview(self):
        """仅有导出权限的普通用户不能访问预览接口。"""
        export_permission = Permission.objects.create(
            name="导出商品 Excel",
            code="products.export_excel",
        )
        exporter = _create_user_with_permissions(
            "PreviewExporter",
            "preview_exporter",
            [export_permission],
        )
        self.client.force_authenticate(exporter)

        response = self.client.post(
            "/api/products/excel/preview/",
            {"file": _build_upload("create", [{"name_zh": "测试"}])},
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_file_extension_empty_and_size_are_request_errors(self):
        """扩展名、空文件和 5 MB 上限由上传参数层拒绝。"""
        cases = [
            SimpleUploadedFile("products.xls", b"not-xlsx"),
            SimpleUploadedFile("products.xlsx", b""),
            SimpleUploadedFile(
                "products.xlsx",
                b"x" * (5 * 1024 * 1024 + 1),
            ),
        ]

        for upload in cases:
            with self.subTest(filename=upload.name, size=upload.size):
                response = self.client.post(
                    "/api/products/excel/preview/",
                    {"file": upload},
                    format="multipart",
                )
                self.assertEqual(
                    response.status_code,
                    status.HTTP_400_BAD_REQUEST,
                )

    def test_corrupt_metadata_header_and_empty_data_are_file_errors(self):
        """伪文件、旧元数据、错误表头和无数据在逐行前拒绝。"""
        corrupt = SimpleUploadedFile("products.xlsx", b"not-a-zip")
        metadata_mismatch = _build_upload(
            "create",
            [{"name_zh": "测试"}],
            metadata_updates={"template_version": "old-version"},
        )
        header_mismatch = _build_upload(
            "create",
            [{"name_zh": "测试"}],
            first_header="unknown_field",
        )
        empty_data = _build_upload("create", [])

        cases = [
            (corrupt, "product_excel_invalid_file"),
            (metadata_mismatch, "product_excel_metadata_mismatch"),
            (header_mismatch, "product_excel_header_mismatch"),
            (empty_data, "product_excel_data_empty"),
        ]
        for upload, expected_code in cases:
            with self.subTest(expected_code=expected_code):
                response = self.client.post(
                    "/api/products/excel/preview/",
                    {"file": upload},
                    format="multipart",
                )
                self.assertEqual(
                    response.status_code,
                    status.HTTP_400_BAD_REQUEST,
                )
                self.assertEqual(
                    response.data["code"],
                    expected_code,
                )

    def test_more_than_1000_declared_rows_is_rejected(self):
        """商品数据工作表声明超过 1000 行时按文件级错误拒绝。"""
        upload = _build_upload(
            "create",
            [{"name_zh": f"商品 {index}"} for index in range(1001)],
        )

        response = self.client.post(
            "/api/products/excel/preview/",
            {"file": upload},
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            response.data["code"],
            "product_excel_row_limit_exceeded",
        )


def _build_upload(
    template_type,
    rows,
    *,
    formula_fields=None,
    metadata_updates=None,
    first_header=None,
):
    """基于正式模板生成接口上传测试文件。"""
    content = build_product_excel_template(template_type)
    workbook = load_workbook(BytesIO(content))
    data_sheet = workbook["商品数据"]
    field_codes = [cell.value for cell in data_sheet[1]]

    if first_header is not None:
        data_sheet.cell(row=1, column=1, value=first_header)

    for row_index, row_data in enumerate(rows, start=2):
        for column_index, field_code in enumerate(field_codes, start=1):
            value = row_data.get(field_code)
            if field_code in (formula_fields or set()):
                value = value or "=1+1"
            data_sheet.cell(
                row=row_index,
                column=column_index,
                value=value,
            )

    if metadata_updates:
        metadata_sheet = workbook["模板信息"]
        metadata_rows = {
            row[0].value: row[0].row
            for row in metadata_sheet.iter_rows()
        }
        for key, value in metadata_updates.items():
            metadata_sheet.cell(
                row=metadata_rows[key],
                column=2,
                value=value,
            )

    output = BytesIO()
    workbook.save(output)
    workbook.close()
    return SimpleUploadedFile(
        f"product-{template_type}.xlsx",
        output.getvalue(),
        content_type=(
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet"
        ),
    )


def _error_codes(row):
    """读取单行稳定错误编码集合。"""
    return {error["code"] for error in row["errors"]}


def _create_user(username, *, is_root=False, role=None):
    """创建商品 Excel 预览测试用户。"""
    user = User(
        username=username,
        nickname=username,
        status=User.Status.ACTIVE,
        is_root=is_root,
        role=role,
    )
    user.set_password("SecurePassword123!")
    user.save()
    return user


def _create_user_with_permissions(username, role_code, permissions):
    """创建只拥有指定商品权限的普通用户。"""
    role = Role.objects.create(
        name=username,
        code=role_code,
        is_active=True,
    )
    role.permissions.add(*permissions)
    return _create_user(username, role=role)
