"""
-*- coding: utf-8 -*-
@File  : test_18_product_excel_create_import_api.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品 Excel 新增确认、原子导入、权限和日志测试
"""

from io import BytesIO
from unittest.mock import patch
from uuid import UUID, uuid4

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
    ProductCategoryRelation,
    ProductImage,
    ProductSensitiveInfo,
    ProductTag,
    ProductTagRelation,
)
from apps.products.models.category import UNCATEGORIZED_CATEGORY_CODE
from apps.products.services import build_product_excel_template
from apps.rbac.models import Permission, Role
from apps.users.models import User


class ProductExcelCreateImportAPITests(TestCase):
    """商品新增模板经确认和复验后整批原子导入。"""

    def setUp(self):
        self.client = APIClient()
        self.root_user = _create_user("ExcelCreateImportRoot", is_root=True)
        self.client.force_authenticate(self.root_user)
        self.category = ProductCategory.objects.create(name="家居")
        self.tag = ProductTag.objects.create(name="热销")
        self.image = ImageAsset.objects.create(
            file="assets/images/excel-import.jpg",
            original_filename="excel-import.jpg",
            image_format=ImageAsset.Format.JPEG,
            mime_type="image/jpeg",
            file_size=100,
            width=10,
            height=10,
            uploaded_by=self.root_user,
        )

    def test_confirmed_create_import_writes_all_relations_and_batch_logs(self):
        """有效新增模板一次写入草稿、关系、敏感资料和批次日志。"""
        upload = _build_upload(
            "create",
            [
                {
                    "sku": "SKU-IMPORT-001",
                    "name_zh": "马克杯",
                    "category_names": "家居",
                    "tag_names": "热销",
                    "image_asset_ids": str(self.image.pk),
                    "purchase_cost": "12.5000",
                    "purchase_currency": "cny",
                },
                {
                    "sku": "SKU-IMPORT-002",
                    "name_zh": "无分类草稿",
                },
            ],
        )

        response = self.client.post(
            "/api/products/excel/import/create/",
            {"file": upload, "confirm": "true"},
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["template_type"], "create")
        self.assertEqual(response.data["imported_count"], 2)
        self.assertEqual(
            [item["row_number"] for item in response.data["results"]],
            [2, 3],
        )
        self.assertTrue(
            all(
                item["status"] == Product.Status.DRAFT
                for item in response.data["results"]
            )
        )

        first = Product.objects.get(sku="SKU-IMPORT-001")
        second = Product.objects.get(sku="SKU-IMPORT-002")
        self.assertEqual(first.created_by, self.root_user)
        self.assertEqual(
            list(
                ProductCategoryRelation.objects.filter(
                    product=first,
                ).values_list("category_id", flat=True)
            ),
            [self.category.pk],
        )
        self.assertTrue(
            ProductTagRelation.objects.filter(
                product=first,
                tag=self.tag,
            ).exists()
        )
        self.assertTrue(
            ProductImage.objects.filter(
                product=first,
                image_asset=self.image,
                sort_order=0,
            ).exists()
        )
        sensitive = ProductSensitiveInfo.objects.get(product=first)
        self.assertEqual(str(sensitive.purchase_cost), "12.5000")
        self.assertEqual(sensitive.purchase_currency, "CNY")
        self.assertEqual(
            second.category_relations.get().category.code,
            UNCATEGORIZED_CATEGORY_CODE,
        )

        batch_id = UUID(response.data["batch_id"])
        logs = OperationLog.objects.filter(action="products.create")
        self.assertEqual(logs.count(), 2)
        self.assertSetEqual(
            set(logs.values_list("batch_id", flat=True)),
            {batch_id},
        )
        first_log = logs.get(target_id=str(first.pk))
        self.assertEqual(
            first_log.changes["changed_sensitive_fields"],
            ["purchase_cost", "purchase_currency"],
        )
        self.assertNotIn("12.5000", str(first_log.changes))
        self.assertEqual(first_log.changes["excel_import"]["row_number"], 2)

    def test_confirmation_is_required_and_extra_fields_are_rejected(self):
        """缺少确认、明确拒绝和额外控制参数都不执行导入。"""
        cases = [
            {},
            {"confirm": "false"},
            {"confirm": "true", "partial": "true"},
        ]

        for extra in cases:
            with self.subTest(extra=extra):
                payload = {
                    "file": _build_upload(
                        "create",
                        [{"sku": "SKU-CONFIRM"}],
                    ),
                    **extra,
                }
                response = self.client.post(
                    "/api/products/excel/import/create/",
                    payload,
                    format="multipart",
                )
                self.assertEqual(
                    response.status_code,
                    status.HTTP_400_BAD_REQUEST,
                )

        self.assertFalse(Product.objects.filter(sku="SKU-CONFIRM").exists())

    def test_update_template_is_rejected_without_writes(self):
        """新增导入接口不能执行更新模板。"""
        existing = Product.objects.create(sku="SKU-UPDATE-TEMPLATE")
        upload = _build_upload(
            "update",
            [{"sku": existing.sku, "name_zh": "不能更新"}],
        )

        response = self.client.post(
            "/api/products/excel/import/create/",
            {"file": upload, "confirm": "true"},
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            response.data["code"],
            "product_excel_create_template_required",
        )
        existing.refresh_from_db()
        self.assertEqual(existing.name_zh, "")

    def test_validation_failure_returns_current_preview_without_writes(self):
        """执行时重新校验，任一行错误都会拒绝整批。"""
        Product.objects.create(sku="SKU-CONFLICT")
        upload = _build_upload(
            "create",
            [
                {"sku": "SKU-VALID", "name_zh": "本可成功"},
                {"sku": "sku-conflict", "name_zh": "当前冲突"},
            ],
        )

        response = self.client.post(
            "/api/products/excel/import/create/",
            {"file": upload, "confirm": "true"},
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            response.data["code"],
            "product_excel_validation_failed",
        )
        self.assertEqual(response.data["preview"]["invalid_count"], 1)
        rendered = response.json()
        self.assertEqual(
            rendered["errors"]["preview"]["invalid_count"],
            1,
        )
        self.assertFalse(Product.objects.filter(sku="SKU-VALID").exists())
        self.assertFalse(OperationLog.objects.exists())

    def test_sensitive_fields_require_additional_permission(self):
        """只有导入权限时普通字段可导入，敏感字段会整批拒绝。"""
        import_permission = Permission.objects.create(
            name="导入商品 Excel",
            code="products.import_excel",
        )
        importer = _create_user_with_permissions(
            "CreateExcelImporter",
            "create_excel_importer",
            [import_permission],
        )
        self.client.force_authenticate(importer)

        denied_response = self.client.post(
            "/api/products/excel/import/create/",
            {
                "file": _build_upload(
                    "create",
                    [
                        {
                            "sku": "SKU-SENSITIVE-DENIED",
                            "purchase_cost": "10",
                            "purchase_currency": "CNY",
                        }
                    ],
                ),
                "confirm": "true",
            },
            format="multipart",
        )
        allowed_response = self.client.post(
            "/api/products/excel/import/create/",
            {
                "file": _build_upload(
                    "create",
                    [{"sku": "SKU-NORMAL-ALLOWED"}],
                ),
                "confirm": "true",
            },
            format="multipart",
        )

        self.assertEqual(
            denied_response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(allowed_response.status_code, status.HTTP_201_CREATED)
        self.assertFalse(
            Product.objects.filter(sku="SKU-SENSITIVE-DENIED").exists()
        )
        self.assertTrue(
            Product.objects.filter(sku="SKU-NORMAL-ALLOWED").exists()
        )

    def test_import_permission_is_required(self):
        """没有商品 Excel 导入权限不能执行新增导入。"""
        ordinary_user = _create_user("NoExcelImportPermission")
        self.client.force_authenticate(ordinary_user)

        response = self.client.post(
            "/api/products/excel/import/create/",
            {
                "file": _build_upload(
                    "create",
                    [{"sku": "SKU-NO-PERMISSION"}],
                ),
                "confirm": "true",
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(Product.objects.exists())

    @patch(
        "apps.products.services.product_create_service.create_operation_log",
    )
    def test_unexpected_failure_rolls_back_entire_import(self, mock_log):
        """第二行日志失败时第一行及全部关系也回滚。"""
        mock_log.side_effect = [None, RuntimeError("audit failed")]
        upload = _build_upload(
            "create",
            [
                {"sku": "SKU-ROLLBACK-001"},
                {"sku": "SKU-ROLLBACK-002"},
            ],
        )

        with self.assertRaisesMessage(RuntimeError, "audit failed"):
            self.client.post(
                "/api/products/excel/import/create/",
                {"file": upload, "confirm": "true"},
                format="multipart",
            )

        self.assertFalse(
            Product.objects.filter(sku__startswith="SKU-ROLLBACK").exists()
        )
        self.assertFalse(ProductCategoryRelation.objects.exists())

    def test_client_batch_id_is_reused_and_missing_id_is_generated(self):
        """合法请求头批次编号复用，缺失时生成 UUID v4。"""
        batch_id = uuid4()
        client_response = self.client.post(
            "/api/products/excel/import/create/",
            {
                "file": _build_upload(
                    "create",
                    [{"sku": "SKU-BATCH-HEADER"}],
                ),
                "confirm": "true",
            },
            format="multipart",
            HTTP_X_BATCH_ID=str(batch_id),
        )
        generated_response = self.client.post(
            "/api/products/excel/import/create/",
            {
                "file": _build_upload(
                    "create",
                    [{"sku": "SKU-BATCH-GENERATED"}],
                ),
                "confirm": "true",
            },
            format="multipart",
        )

        self.assertEqual(UUID(client_response.data["batch_id"]), batch_id)
        generated_id = UUID(generated_response.data["batch_id"])
        self.assertEqual(generated_id.version, 4)
        self.assertNotEqual(generated_id, batch_id)


def _build_upload(template_type, rows):
    """基于正式模板生成新增导入测试文件。"""
    content = build_product_excel_template(template_type)
    workbook = load_workbook(BytesIO(content))
    sheet = workbook["商品数据"]
    field_codes = [cell.value for cell in sheet[1]]
    for row_index, row_data in enumerate(rows, start=2):
        for column_index, field_code in enumerate(field_codes, start=1):
            sheet.cell(
                row=row_index,
                column=column_index,
                value=row_data.get(field_code),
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


def _create_user(username, *, is_root=False, role=None):
    """创建商品 Excel 新增导入测试用户。"""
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
    """创建拥有指定商品权限的普通用户。"""
    role = Role.objects.create(
        name=username,
        code=role_code,
        is_active=True,
    )
    role.permissions.add(*permissions)
    return _create_user(username, role=role)
