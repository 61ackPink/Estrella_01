"""
-*- coding: utf-8 -*-
@File  : test_16_product_excel_template_api.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品 Excel 新增更新模板、字段契约和权限测试
"""

from io import BytesIO

from django.test import TestCase
from openpyxl import load_workbook
from rest_framework import status
from rest_framework.test import APIClient

from apps.products.services import build_product_excel_template
from apps.rbac.models import Permission, Role
from apps.users.models import User


class ProductExcelTemplateAPITests(TestCase):
    """商品 Excel 模板下载接口返回稳定版本和字段契约。"""

    def setUp(self):
        self.client = APIClient()
        self.root_user = _create_user("ProductExcelRoot", is_root=True)
        self.client.force_authenticate(self.root_user)

    def test_create_template_downloads_versioned_xlsx(self):
        """新增模板使用固定文件名、类型和版本元数据。"""
        response = self.client.get(
            "/api/products/excel/templates/create/",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response["Content-Type"],
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet",
        )
        self.assertEqual(
            response["Content-Disposition"],
            'attachment; filename="product-create-template-v1.xlsx"',
        )
        self.assertEqual(
            response["X-Template-Version"],
            "product-internal-v1",
        )

        workbook = _load_workbook(response.content)
        self.assertEqual(
            workbook.sheetnames,
            ["商品数据", "填写说明", "模板信息"],
        )
        metadata = _get_metadata(workbook)
        self.assertEqual(metadata["template_type"], "create")
        self.assertEqual(metadata["entity"], "internal_product")
        self.assertEqual(metadata["relation_separator"], "|")
        self.assertEqual(metadata["max_data_rows"], 1000)
        self.assertEqual(metadata["max_file_size_mb"], 5)
        self.assertEqual(workbook["模板信息"].sheet_state, "hidden")

    def test_create_template_matches_current_draft_creation_rules(self):
        """新增模板不把旧规划中的必填规则写成当前已实现约束。"""
        response = self.client.get(
            "/api/products/excel/templates/create/",
        )
        workbook = _load_workbook(response.content)
        instructions = _get_instructions(workbook)

        self.assertEqual(
            instructions["sku"]["behavior"],
            "可选；空值按无 SKU 草稿创建",
        )
        self.assertEqual(instructions["name_zh"]["behavior"], "可选")
        self.assertEqual(
            instructions["category_names"]["behavior"],
            "可选；空白时自动归入“未分类”",
        )
        self.assertNotIn("status", _get_field_codes(workbook))

    def test_update_template_uses_sku_as_lookup_and_blank_keeps_values(self):
        """更新模板以 SKU 定位，且不把空白解释为清空。"""
        response = self.client.get(
            "/api/products/excel/templates/update/",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        workbook = _load_workbook(response.content)
        metadata = _get_metadata(workbook)
        instructions = _get_instructions(workbook)

        self.assertEqual(metadata["template_type"], "update")
        self.assertEqual(
            instructions["sku"]["behavior"],
            "必填；仅用于定位商品，不会修改 SKU",
        )
        self.assertEqual(
            instructions["name_zh"]["behavior"],
            "空白保留原值",
        )
        self.assertEqual(
            instructions["image_asset_ids"]["behavior"],
            "空白保留原图片",
        )

    def test_relations_and_sensitive_fields_have_explicit_contracts(self):
        """分类标签图片和敏感字段都声明匹配方式与额外权限。"""
        response = self.client.get(
            "/api/products/excel/templates/create/",
        )
        instructions = _get_instructions(_load_workbook(response.content))

        self.assertIn("| 分隔", instructions["category_names"]["format"])
        self.assertIn("精确", instructions["category_names"]["format"])
        self.assertIn("| 分隔", instructions["tag_names"]["format"])
        image_description = instructions["image_asset_ids"]["description"]
        self.assertIn("已有图片资源", image_description)
        self.assertIn("不支持外部图片地址", image_description)
        for field_code in {
            "purchase_cost",
            "purchase_currency",
            "reference_price",
            "reference_currency",
            "purchase_url",
            "contact_phone",
            "purchase_notes",
        }:
            self.assertEqual(
                instructions[field_code]["permission"],
                "products.update_sensitive",
            )

    def test_import_permission_is_required_for_both_templates(self):
        """模板下载只授权给拥有商品 Excel 导入权限的用户。"""
        import_permission = Permission.objects.create(
            name="导入商品 Excel",
            code="products.import_excel",
        )
        export_permission = Permission.objects.create(
            name="导出商品 Excel",
            code="products.export_excel",
        )
        importer = _create_user_with_permission(
            "ProductExcelImporter",
            "product_excel_importer",
            import_permission,
        )
        exporter = _create_user_with_permission(
            "ProductExcelExporter",
            "product_excel_exporter",
            export_permission,
        )

        self.client.force_authenticate(importer)
        create_response = self.client.get(
            "/api/products/excel/templates/create/",
        )
        update_response = self.client.get(
            "/api/products/excel/templates/update/",
        )
        self.client.force_authenticate(exporter)
        denied_response = self.client.get(
            "/api/products/excel/templates/create/",
        )

        self.assertEqual(create_response.status_code, status.HTTP_200_OK)
        self.assertEqual(update_response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            denied_response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_unknown_template_path_returns_404(self):
        """路由仅公开新增和更新两种模板。"""
        response = self.client.get(
            "/api/products/excel/templates/unknown/",
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_service_rejects_unknown_template_type(self):
        """模板服务拒绝绕过路由传入的未知类型。"""
        with self.assertRaisesMessage(
            ValueError,
            "不支持的商品 Excel 模板类型。",
        ):
            build_product_excel_template("unknown")


def _load_workbook(content):
    """从接口响应二进制读取工作簿。"""
    return load_workbook(BytesIO(content), data_only=True)


def _get_field_codes(workbook):
    """读取商品数据表第一行稳定字段编码。"""
    return [cell.value for cell in workbook["商品数据"][1]]


def _get_metadata(workbook):
    """读取隐藏模板元数据键值。"""
    return {
        row[0].value: row[1].value
        for row in workbook["模板信息"].iter_rows()
    }


def _get_instructions(workbook):
    """按字段编码读取填写说明。"""
    return {
        row[0].value: {
            "name": row[1].value,
            "behavior": row[2].value,
            "format": row[3].value,
            "permission": row[4].value,
            "description": row[5].value,
        }
        for row in workbook["填写说明"].iter_rows(min_row=2)
    }


def _create_user(username, *, is_root=False, role=None):
    """创建商品 Excel 接口测试用户。"""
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


def _create_user_with_permission(username, role_code, permission):
    """创建只拥有指定商品 Excel 权限的用户。"""
    role = Role.objects.create(
        name=username,
        code=role_code,
        is_active=True,
    )
    role.permissions.add(permission)
    return _create_user(username, role=role)
