"""
-*- coding: utf-8 -*-
@File  : test_20_product_excel_export_contract.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品 Excel 导出参数、字段契约和查询范围测试
"""

from unittest.mock import patch

from django.test import TestCase

from apps.products.api.serializers import ProductExcelExportSerializer
from apps.products.exceptions import ProductExcelExportError
from apps.products.models import Product, ProductSensitiveInfo
from apps.products.services.product_excel_export_service import (
    PRODUCT_EXCEL_EXPORT_DEFAULT_FIELD_CODES,
    prepare_product_excel_export,
    resolve_product_excel_export_fields,
)


class ProductExcelExportContractTests(TestCase):
    """验证商品导出字段、范围和查询结果契约。"""

    @classmethod
    def setUpTestData(cls):
        cls.first = Product.objects.create(
            sku="EXPORT-001",
            name_zh="导出商品一",
            status=Product.Status.ACTIVE,
        )
        cls.second = Product.objects.create(
            sku="EXPORT-002",
            name_zh="导出商品二",
            status=Product.Status.DISABLED,
        )
        cls.third = Product.objects.create(
            sku="EXPORT-003",
            name_zh="导出商品三",
            status=Product.Status.ACTIVE,
        )
        ProductSensitiveInfo.objects.create(
            product=cls.first,
            purchase_cost="10.0000",
            purchase_currency="CNY",
        )

    def test_serializer_accepts_exclusive_selected_and_filtered_scopes(self):
        """两种范围使用互斥参数，并拒绝重复字段和未知参数。"""
        selected = ProductExcelExportSerializer(
            data={
                "scope": "selected",
                "product_ids": [self.third.pk, self.first.pk],
                "fields": ["sku", "name_zh"],
            }
        )
        filtered = ProductExcelExportSerializer(
            data={
                "scope": "filtered",
                "filters": {"status": Product.Status.ACTIVE},
            }
        )

        self.assertTrue(selected.is_valid(), selected.errors)
        self.assertTrue(filtered.is_valid(), filtered.errors)

        invalid_cases = (
            {"scope": "selected"},
            {
                "scope": "selected",
                "product_ids": [self.first.pk],
                "filters": {"status": Product.Status.ACTIVE},
            },
            {
                "scope": "selected",
                "product_ids": [self.first.pk, self.first.pk],
            },
            {
                "scope": "filtered",
                "product_ids": [self.first.pk],
            },
            {
                "scope": "filtered",
                "fields": ["sku", "sku"],
            },
            {
                "scope": "filtered",
                "filters": {"unknown_filter": "ignored"},
            },
            {"scope": "filtered", "unknown": True},
        )
        for data in invalid_cases:
            with self.subTest(data=data):
                serializer = ProductExcelExportSerializer(data=data)
                self.assertFalse(serializer.is_valid())

    def test_field_resolution_preserves_order_and_sensitive_permission(self):
        """默认字段不敏感，自选字段保序且敏感字段需要查看权限。"""
        default_fields = resolve_product_excel_export_fields(
            can_view_sensitive=False,
        )
        self.assertEqual(
            tuple(field.code for field in default_fields),
            PRODUCT_EXCEL_EXPORT_DEFAULT_FIELD_CODES,
        )
        self.assertFalse(any(field.sensitive for field in default_fields))

        with self.assertRaises(ProductExcelExportError) as caught:
            resolve_product_excel_export_fields(
                ["purchase_cost", "sku"],
                can_view_sensitive=False,
            )
        self.assertEqual(
            caught.exception.code,
            "product_excel_export_sensitive_permission_required",
        )

        sensitive_fields = resolve_product_excel_export_fields(
            ["purchase_cost", "sku"],
            can_view_sensitive=True,
        )
        self.assertEqual(
            [field.code for field in sensitive_fields],
            ["purchase_cost", "sku"],
        )

    def test_selected_plan_preserves_ids_and_rejects_missing_products(self):
        """选中商品按提交顺序导出，任一编号不存在时整批拒绝。"""
        plan = prepare_product_excel_export(
            scope="selected",
            product_ids=[self.third.pk, self.first.pk],
            field_codes=["sku"],
        )

        self.assertEqual(plan.total_count, 2)
        self.assertEqual(
            list(plan.queryset.values_list("pk", flat=True)),
            [self.third.pk, self.first.pk],
        )

        with self.assertRaises(ProductExcelExportError) as caught:
            prepare_product_excel_export(
                scope="selected",
                product_ids=[self.first.pk, 999999],
                field_codes=["sku"],
            )
        self.assertEqual(
            caught.exception.code,
            "product_excel_export_products_not_found",
        )
        self.assertEqual(
            caught.exception.details["missing_product_ids"],
            [999999],
        )

        with self.assertRaises(ProductExcelExportError) as duplicate_caught:
            prepare_product_excel_export(
                scope="selected",
                product_ids=[self.first.pk, self.first.pk],
                field_codes=["sku"],
            )
        self.assertEqual(
            duplicate_caught.exception.code,
            "product_excel_export_product_ids_duplicate",
        )

    def test_filtered_plan_reuses_list_filters_and_sensitive_loading(self):
        """筛选导出沿用列表口径，并按字段决定是否关联敏感资料。"""
        plan = prepare_product_excel_export(
            scope="filtered",
            filters={"status": Product.Status.ACTIVE},
            field_codes=["sku", "purchase_cost"],
            can_view_sensitive=True,
        )

        self.assertEqual(plan.total_count, 2)
        self.assertTrue(plan.includes_sensitive)
        self.assertEqual(
            set(plan.queryset.values_list("pk", flat=True)),
            {self.first.pk, self.third.pk},
        )

    def test_plan_rejects_empty_result_and_row_limit(self):
        """空结果和超过同步导出上限的范围不能进入文件生成。"""
        with self.assertRaises(ProductExcelExportError) as empty_caught:
            prepare_product_excel_export(
                scope="filtered",
                filters={"sku": "NOT-FOUND"},
                field_codes=["sku"],
            )
        self.assertEqual(
            empty_caught.exception.code,
            "product_excel_export_empty",
        )

        with patch(
            "apps.products.services.product_excel_export_service."
            "PRODUCT_EXCEL_EXPORT_MAX_ROWS",
            1,
        ):
            with self.assertRaises(ProductExcelExportError) as limit_caught:
                prepare_product_excel_export(
                    scope="filtered",
                    field_codes=["sku"],
                )
        self.assertEqual(
            limit_caught.exception.code,
            "product_excel_export_row_limit_exceeded",
        )
