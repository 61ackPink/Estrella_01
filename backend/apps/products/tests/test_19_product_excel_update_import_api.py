"""
-*- coding: utf-8 -*-
@File  : test_19_product_excel_update_import_api.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品 Excel 更新确认、原子执行、权限和日志测试
"""

from decimal import Decimal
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
from apps.products.exceptions import ProductManageError
from apps.products.models import (
    Product,
    ProductCategory,
    ProductCategoryRelation,
    ProductImage,
    ProductSensitiveInfo,
    ProductTag,
    ProductTagRelation,
)
from apps.products.services import build_product_excel_template
from apps.rbac.models import Permission, Role
from apps.users.models import User


class ProductExcelUpdateImportAPITests(TestCase):
    """商品更新模板经确认和复验后整批原子执行。"""

    def setUp(self):
        self.client = APIClient()
        self.root_user = _create_user("ExcelUpdateImportRoot", is_root=True)
        self.client.force_authenticate(self.root_user)
        self.old_category = ProductCategory.objects.create(name="旧分类")
        self.new_category = ProductCategory.objects.create(name="新分类")
        self.old_tag = ProductTag.objects.create(name="旧标签")
        self.new_tag = ProductTag.objects.create(name="新标签")
        self.old_image = _create_image(self.root_user, "old.jpg")
        self.new_image = _create_image(self.root_user, "new.jpg")

    def test_confirmed_update_import_updates_all_data_with_one_log(self):
        """普通字段、关系和敏感资料合并更新并只写一条日志。"""
        product = self._create_product_with_relations(
            sku="SKU-UPDATE-001",
            name_zh="旧名称",
            name_en="保留英文名",
            length_cm=Decimal("1.00"),
        )
        ProductSensitiveInfo.objects.create(
            product=product,
            purchase_cost=Decimal("10.0000"),
            purchase_currency="CNY",
            reference_price=Decimal("20.0000"),
            reference_currency="USD",
            purchase_notes="旧备注",
        )
        upload = _build_upload(
            "update",
            [
                {
                    "sku": "sku-update-001",
                    "name_zh": "新名称",
                    "length_cm": "2.50",
                    "category_names": self.new_category.name,
                    "tag_names": self.new_tag.name,
                    "image_asset_ids": str(self.new_image.pk),
                    "purchase_cost": "11.0000",
                    "purchase_notes": "新备注",
                }
            ],
        )

        response = self.client.post(
            "/api/products/excel/import/update/",
            {"file": upload, "confirm": "true"},
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["template_type"], "update")
        self.assertEqual(response.data["updated_count"], 1)
        result = response.data["results"][0]
        self.assertEqual(result["product_id"], product.pk)
        self.assertEqual(result["status"], Product.Status.DRAFT)
        self.assertEqual(
            result["changed_fields"],
            [
                "name_zh",
                "length_cm",
                "category_names",
                "tag_names",
                "image_asset_ids",
                "purchase_cost",
                "purchase_notes",
            ],
        )

        product.refresh_from_db()
        self.assertEqual(product.sku, "SKU-UPDATE-001")
        self.assertEqual(product.name_zh, "新名称")
        self.assertEqual(product.name_en, "保留英文名")
        self.assertEqual(product.length_cm, Decimal("2.50"))
        self.assertEqual(
            product.category_relations.get().category,
            self.new_category,
        )
        self.assertEqual(
            product.tag_relations.get().tag,
            self.new_tag,
        )
        self.assertEqual(
            product.image_relations.get().image_asset,
            self.new_image,
        )
        sensitive = product.sensitive_info
        self.assertEqual(sensitive.purchase_cost, Decimal("11.0000"))
        self.assertEqual(sensitive.purchase_currency, "CNY")
        self.assertEqual(sensitive.purchase_notes, "新备注")

        log = OperationLog.objects.get(action="products.update")
        self.assertEqual(log.batch_id, UUID(response.data["batch_id"]))
        self.assertEqual(
            log.changes["changed_sensitive_fields"],
            ["purchase_cost", "purchase_notes"],
        )
        self.assertEqual(log.changes["excel_import"]["row_number"], 2)
        self.assertNotIn("11.0000", str(log.changes))
        self.assertNotIn("新备注", str(log.changes))

    def test_active_product_keeps_status_after_combined_relation_update(self):
        """正常商品更新分类和图片后仍执行完整性校验并保持正常。"""
        product = self._create_product_with_relations(
            sku="SKU-UPDATE-ACTIVE",
            name_zh="正常商品",
            status=Product.Status.ACTIVE,
        )

        response = self.client.post(
            "/api/products/excel/import/update/",
            {
                "file": _build_upload(
                    "update",
                    [
                        {
                            "sku": product.sku,
                            "category_names": self.new_category.name,
                            "image_asset_ids": str(self.new_image.pk),
                        }
                    ],
                ),
                "confirm": "true",
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        product.refresh_from_db()
        self.assertEqual(product.status, Product.Status.ACTIVE)
        self.assertEqual(
            product.category_relations.get().category,
            self.new_category,
        )
        self.assertEqual(
            product.image_relations.get().image_asset,
            self.new_image,
        )

    def test_confirmation_is_required_and_extra_fields_are_rejected(self):
        """缺少确认、明确拒绝和额外控制参数都不执行更新。"""
        product = Product.objects.create(
            sku="SKU-UPDATE-CONFIRM",
            name_zh="原名称",
        )
        cases = [
            {},
            {"confirm": "false"},
            {"confirm": "true", "partial": "true"},
        ]

        for extra in cases:
            with self.subTest(extra=extra):
                response = self.client.post(
                    "/api/products/excel/import/update/",
                    {
                        "file": _build_upload(
                            "update",
                            [{"sku": product.sku, "name_zh": "新名称"}],
                        ),
                        **extra,
                    },
                    format="multipart",
                )
                self.assertEqual(
                    response.status_code,
                    status.HTTP_400_BAD_REQUEST,
                )

        product.refresh_from_db()
        self.assertEqual(product.name_zh, "原名称")

    def test_create_template_is_rejected_without_writes(self):
        """更新导入接口不能执行新增模板。"""
        response = self.client.post(
            "/api/products/excel/import/update/",
            {
                "file": _build_upload(
                    "create",
                    [{"sku": "SKU-CREATE-TEMPLATE"}],
                ),
                "confirm": "true",
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            response.data["code"],
            "product_excel_update_template_required",
        )
        self.assertFalse(
            Product.objects.filter(sku="SKU-CREATE-TEMPLATE").exists()
        )

    def test_validation_failure_returns_preview_without_partial_updates(self):
        """任一行定位失败时有效行也不会提前更新。"""
        product = Product.objects.create(
            sku="SKU-UPDATE-VALID",
            name_zh="原名称",
        )
        response = self.client.post(
            "/api/products/excel/import/update/",
            {
                "file": _build_upload(
                    "update",
                    [
                        {"sku": product.sku, "name_zh": "本可更新"},
                        {"sku": "SKU-NOT-FOUND", "name_zh": "不存在"},
                    ],
                ),
                "confirm": "true",
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            response.data["code"],
            "product_excel_validation_failed",
        )
        self.assertEqual(response.data["preview"]["invalid_count"], 1)
        product.refresh_from_db()
        self.assertEqual(product.name_zh, "原名称")
        self.assertFalse(OperationLog.objects.exists())

    def test_sensitive_fields_require_additional_permission(self):
        """只有导入权限时普通更新可执行，敏感更新整批拒绝。"""
        import_permission = Permission.objects.create(
            name="导入商品 Excel",
            code="products.import_excel",
        )
        importer = _create_user_with_permissions(
            "UpdateExcelImporter",
            "update_excel_importer",
            [import_permission],
        )
        sensitive_product = Product.objects.create(
            sku="SKU-UPDATE-SENSITIVE",
        )
        ordinary_product = Product.objects.create(
            sku="SKU-UPDATE-ORDINARY",
        )
        self.client.force_authenticate(importer)

        denied_response = self.client.post(
            "/api/products/excel/import/update/",
            {
                "file": _build_upload(
                    "update",
                    [
                        {
                            "sku": sensitive_product.sku,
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
            "/api/products/excel/import/update/",
            {
                "file": _build_upload(
                    "update",
                    [
                        {
                            "sku": ordinary_product.sku,
                            "name_zh": "普通更新成功",
                        }
                    ],
                ),
                "confirm": "true",
            },
            format="multipart",
        )

        self.assertEqual(
            denied_response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(allowed_response.status_code, status.HTTP_200_OK)
        self.assertFalse(
            ProductSensitiveInfo.objects.filter(
                product=sensitive_product,
            ).exists()
        )
        ordinary_product.refresh_from_db()
        self.assertEqual(ordinary_product.name_zh, "普通更新成功")

    def test_import_permission_is_required(self):
        """没有商品 Excel 导入权限不能执行更新。"""
        product = Product.objects.create(sku="SKU-UPDATE-NO-PERMISSION")
        self.client.force_authenticate(_create_user("NoUpdatePermission"))

        response = self.client.post(
            "/api/products/excel/import/update/",
            {
                "file": _build_upload(
                    "update",
                    [{"sku": product.sku, "name_zh": "不能修改"}],
                ),
                "confirm": "true",
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        product.refresh_from_db()
        self.assertEqual(product.name_zh, "")

    @patch(
        "apps.products.services.product_update_service.create_operation_log",
    )
    def test_unexpected_failure_rolls_back_entire_update(self, mock_log):
        """第二行日志失败时第一行修改也完整回滚。"""
        first = Product.objects.create(sku="SKU-UPDATE-ROLLBACK-001")
        second = Product.objects.create(sku="SKU-UPDATE-ROLLBACK-002")
        mock_log.side_effect = [None, RuntimeError("audit failed")]

        with self.assertRaisesMessage(RuntimeError, "audit failed"):
            self.client.post(
                "/api/products/excel/import/update/",
                {
                    "file": _build_upload(
                        "update",
                        [
                            {"sku": first.sku, "name_zh": "第一行"},
                            {"sku": second.sku, "name_zh": "第二行"},
                        ],
                    ),
                    "confirm": "true",
                },
                format="multipart",
            )

        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual(first.name_zh, "")
        self.assertEqual(second.name_zh, "")

    @patch(
        "apps.products.services.product_excel_update_service.update_product",
    )
    def test_execution_data_change_returns_stable_error(self, mock_update):
        """复验后发生业务变化时返回稳定错误并保持原数据。"""
        product = Product.objects.create(sku="SKU-UPDATE-DATA-CHANGED")
        mock_update.side_effect = ProductManageError(
            "商品信息没有变化。",
            code="product_not_changed",
        )

        response = self.client.post(
            "/api/products/excel/import/update/",
            {
                "file": _build_upload(
                    "update",
                    [{"sku": product.sku, "name_zh": "准备修改"}],
                ),
                "confirm": "true",
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["code"], "product_excel_data_changed")
        self.assertEqual(response.data["row_number"], 2)
        self.assertEqual(response.data["cause_code"], "product_not_changed")
        product.refresh_from_db()
        self.assertEqual(product.name_zh, "")

    def test_client_batch_id_is_reused_and_missing_id_is_generated(self):
        """合法请求头批次编号复用，缺失时生成 UUID v4。"""
        first = Product.objects.create(sku="SKU-UPDATE-BATCH-HEADER")
        second = Product.objects.create(sku="SKU-UPDATE-BATCH-GENERATED")
        batch_id = uuid4()

        client_response = self.client.post(
            "/api/products/excel/import/update/",
            {
                "file": _build_upload(
                    "update",
                    [{"sku": first.sku, "name_zh": "请求头批次"}],
                ),
                "confirm": "true",
            },
            format="multipart",
            HTTP_X_BATCH_ID=str(batch_id),
        )
        generated_response = self.client.post(
            "/api/products/excel/import/update/",
            {
                "file": _build_upload(
                    "update",
                    [{"sku": second.sku, "name_zh": "生成批次"}],
                ),
                "confirm": "true",
            },
            format="multipart",
        )

        self.assertEqual(UUID(client_response.data["batch_id"]), batch_id)
        generated_id = UUID(generated_response.data["batch_id"])
        self.assertEqual(generated_id.version, 4)
        self.assertNotEqual(generated_id, batch_id)

    def _create_product_with_relations(self, **kwargs):
        """创建带旧分类、标签和图片关系的商品。"""
        product = Product.objects.create(
            created_by=self.root_user,
            updated_by=self.root_user,
            **kwargs,
        )
        ProductCategoryRelation.objects.create(
            product=product,
            category=self.old_category,
            sort_order=0,
        )
        ProductTagRelation.objects.create(
            product=product,
            tag=self.old_tag,
        )
        ProductImage.objects.create(
            product=product,
            image_asset=self.old_image,
            sort_order=0,
        )
        return product


def _build_upload(template_type, rows):
    """基于正式模板生成更新导入测试文件。"""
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


def _create_image(user, filename):
    """创建商品更新导入测试图片资源。"""
    return ImageAsset.objects.create(
        file=f"assets/images/{filename}",
        original_filename=filename,
        image_format=ImageAsset.Format.JPEG,
        mime_type="image/jpeg",
        file_size=100,
        width=10,
        height=10,
        uploaded_by=user,
    )


def _create_user(username, *, is_root=False, role=None):
    """创建商品 Excel 更新导入测试用户。"""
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
