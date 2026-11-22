"""
-*- coding: utf-8 -*-
@File  : test_21_product_excel_export_api.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品 Excel 数据导出、权限和审计接口测试
"""

from io import BytesIO
from unittest.mock import patch

from django.test import TestCase
from openpyxl import load_workbook
from rest_framework import status
from rest_framework.test import APIClient

from apps.audit.models import OperationLog
from apps.products.models import (
    Product,
    ProductCategory,
    ProductCategoryRelation,
    ProductSensitiveInfo,
    ProductTag,
    ProductTagRelation,
)
from apps.rbac.models import Permission, Role
from apps.users.models import User


class ProductExcelExportAPITests(TestCase):
    """验证商品导出工作簿、范围、敏感权限和操作日志。"""

    def setUp(self):
        self.client = APIClient()
        self.root_user = _create_user("ProductExportRoot", is_root=True)
        self.client.force_authenticate(self.root_user)
        self.category = ProductCategory.objects.create(name="导出分类")
        self.tag = ProductTag.objects.create(name="导出标签")
        self.first = Product.objects.create(
            sku="EXPORT-001",
            name_zh="=1+1",
            status=Product.Status.ACTIVE,
            created_by=self.root_user,
            updated_by=self.root_user,
        )
        self.second = Product.objects.create(
            sku="EXPORT-002",
            name_zh="普通商品",
            status=Product.Status.DISABLED,
        )
        ProductCategoryRelation.objects.create(
            product=self.first,
            category=self.category,
            sort_order=0,
        )
        ProductTagRelation.objects.create(
            product=self.first,
            tag=self.tag,
        )
        ProductSensitiveInfo.objects.create(
            product=self.first,
            purchase_cost="88.8800",
            purchase_currency="CNY",
            purchase_notes="内部敏感备注",
        )

    def test_selected_export_returns_ordered_safe_xlsx_and_success_log(self):
        """选中导出保序，文本防公式注入，并只写一条脱敏日志。"""
        response = self.client.post(
            "/api/products/excel/export/",
            {
                "scope": "selected",
                "product_ids": [self.second.pk, self.first.pk],
                "fields": [
                    "sku",
                    "name_zh",
                    "category_names",
                    "tag_names",
                    "created_at",
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response["X-Export-Version"], "product-export-v1")
        self.assertEqual(response["X-Exported-Count"], "2")
        self.assertEqual(response["X-Includes-Sensitive"], "false")
        self.assertRegex(
            response["Content-Disposition"],
            r'attachment; filename="product-export-\d{8}-\d{6}\.xlsx"',
        )

        workbook = _load_workbook(response.content)
        self.assertEqual(
            workbook.sheetnames,
            ["商品数据", "字段说明", "导出信息"],
        )
        sheet = workbook["商品数据"]
        self.assertEqual(
            [cell.value for cell in sheet[1]],
            [
                "sku",
                "name_zh",
                "category_names",
                "tag_names",
                "created_at",
            ],
        )
        self.assertEqual(sheet["A2"].value, "EXPORT-002")
        self.assertEqual(sheet["A3"].value, "EXPORT-001")
        self.assertEqual(sheet["B3"].value, "'=1+1")
        self.assertEqual(sheet["B3"].data_type, "s")
        self.assertEqual(sheet["C3"].value, "导出分类")
        self.assertEqual(sheet["D3"].value, "导出标签")
        self.assertIsNotNone(sheet["E2"].value)
        self.assertIsNotNone(sheet["E3"].value)
        self.assertIsNone(sheet["E2"].value.tzinfo)
        self.assertIsNone(sheet["E3"].value.tzinfo)

        metadata = _get_metadata(workbook)
        self.assertEqual(metadata["scope"], "selected")
        self.assertEqual(metadata["total_count"], 2)
        self.assertFalse(metadata["includes_sensitive"])
        self.assertEqual(workbook["导出信息"].sheet_state, "hidden")

        log = OperationLog.objects.get(action="products.export_excel")
        self.assertEqual(log.result, OperationLog.Result.SUCCESS)
        self.assertEqual(log.summary, "导出了商品 Excel")
        self.assertEqual(log.changes["exported_count"], 2)
        self.assertEqual(
            log.changes["exported_fields"],
            [
                "sku",
                "name_zh",
                "category_names",
                "tag_names",
                "created_at",
            ],
        )
        self.assertNotIn("=1+1", str(log.changes))

    def test_filtered_default_export_excludes_sensitive_fields(self):
        """筛选导出复用列表条件，默认字段不含敏感资料。"""
        response = self.client.post(
            "/api/products/excel/export/",
            {
                "scope": "filtered",
                "filters": {"status": Product.Status.ACTIVE},
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response["X-Exported-Count"], "1")
        self.assertEqual(response["X-Includes-Sensitive"], "false")
        sheet = _load_workbook(response.content)["商品数据"]
        headers = [cell.value for cell in sheet[1]]
        self.assertNotIn("purchase_cost", headers)
        self.assertNotIn("purchase_notes", headers)
        self.assertEqual(sheet.cell(row=2, column=2).value, "EXPORT-001")

    def test_sensitive_export_requires_view_permission_and_stays_redacted(self):
        """敏感字段要求查看权限，成功和失败日志都不保存真实值。"""
        export_permission = Permission.objects.create(
            name="导出商品 Excel",
            code="products.export_excel",
        )
        view_sensitive_permission = Permission.objects.create(
            name="查看商品敏感资料",
            code="products.view_sensitive",
        )
        exporter = _create_user_with_permissions(
            "ExportOnly",
            "export_only",
            [export_permission],
        )
        self.client.force_authenticate(exporter)
        request_data = {
            "scope": "selected",
            "product_ids": [self.first.pk],
            "fields": ["sku", "purchase_cost", "purchase_notes"],
        }

        denied_response = self.client.post(
            "/api/products/excel/export/",
            request_data,
            format="json",
        )

        self.assertEqual(
            denied_response.status_code,
            status.HTTP_403_FORBIDDEN,
        )
        denied_log = OperationLog.objects.get(
            action="products.export_excel",
            result=OperationLog.Result.FAILED,
        )
        self.assertEqual(
            denied_log.failure_code,
            "product_excel_export_sensitive_permission_required",
        )
        self.assertNotIn("88.8800", str(denied_log.changes))
        self.assertNotIn("内部敏感备注", str(denied_log.changes))

        exporter.role.permissions.add(view_sensitive_permission)
        success_response = self.client.post(
            "/api/products/excel/export/",
            request_data,
            format="json",
        )

        self.assertEqual(success_response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            success_response["X-Includes-Sensitive"],
            "true",
        )
        sheet = _load_workbook(success_response.content)["商品数据"]
        self.assertEqual(sheet["A2"].value, "EXPORT-001")
        self.assertEqual(sheet["B2"].value, 88.88)
        self.assertEqual(sheet["C2"].value, "内部敏感备注")
        success_log = OperationLog.objects.get(
            action="products.export_excel",
            result=OperationLog.Result.SUCCESS,
        )
        self.assertTrue(success_log.changes["includes_sensitive_fields"])
        self.assertNotIn("88.8800", str(success_log.changes))
        self.assertNotIn("内部敏感备注", str(success_log.changes))

    def test_export_permission_is_required_and_denial_is_audited(self):
        """没有基础导出权限时返回 403 并记录高风险权限拒绝。"""
        ordinary_user = _create_user("NoExportPermission")
        self.client.force_authenticate(ordinary_user)

        response = self.client.post(
            "/api/products/excel/export/",
            {"scope": "filtered"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        log = OperationLog.objects.get(
            action="products.export_excel",
            result=OperationLog.Result.FAILED,
        )
        self.assertEqual(log.module, "rbac")
        self.assertEqual(log.target_type, "product_export")
        self.assertEqual(log.failure_code, "rbac_permission_denied")

    def test_empty_export_returns_stable_error_without_success_log(self):
        """没有符合筛选条件的商品时返回稳定 400 且不记录成功日志。"""
        response = self.client.post(
            "/api/products/excel/export/",
            {
                "scope": "filtered",
                "filters": {"sku": "NOT-FOUND"},
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            response.data["code"],
            "product_excel_export_empty",
        )
        self.assertFalse(
            OperationLog.objects.filter(
                action="products.export_excel",
                result=OperationLog.Result.SUCCESS,
            ).exists()
        )

    def test_audit_failure_prevents_unlogged_file_download(self):
        """审计写入失败时不能把未记录的商品文件返回给调用方。"""
        self.client.raise_request_exception = False
        with patch(
            "apps.products.services.product_excel_export_file_service."
            "create_operation_log",
            side_effect=RuntimeError("audit failed"),
        ):
            response = self.client.post(
                "/api/products/excel/export/",
                {
                    "scope": "selected",
                    "product_ids": [self.first.pk],
                    "fields": ["sku"],
                },
                format="json",
            )

        self.assertEqual(
            response.status_code,
            status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
        self.assertFalse(
            OperationLog.objects.filter(
                action="products.export_excel",
                result=OperationLog.Result.SUCCESS,
            ).exists()
        )


def _load_workbook(content):
    """从导出响应读取工作簿。"""
    return load_workbook(BytesIO(content), data_only=False)


def _get_metadata(workbook):
    """读取隐藏导出元数据。"""
    return {
        row[0].value: row[1].value
        for row in workbook["导出信息"].iter_rows()
    }


def _create_user(username, *, is_root=False, role=None):
    """创建商品导出接口测试用户。"""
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
    """创建拥有指定商品权限的测试用户。"""
    role = Role.objects.create(
        name=username,
        code=role_code,
        is_active=True,
    )
    role.permissions.add(*permissions)
    return _create_user(username, role=role)
