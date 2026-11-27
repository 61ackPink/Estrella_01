"""
-*- coding: utf-8 -*-
@File  : test_05_product_create_api.py
@Author: 61ackPink
@Time  : 2026/11/21
@Desc  : 商品草稿创建接口和事务规则测试
"""

from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.audit.models import OperationLog
from apps.products.exceptions import ProductManageError
from apps.products.models import (
    Product,
    ProductCategory,
    ProductCategoryRelation,
    ProductTag,
    ProductTagRelation,
)
from apps.products.models.category import UNCATEGORIZED_CATEGORY_CODE
from apps.products.services import create_product
from apps.users.models import User


class ProductCreateAPITests(TestCase):
    """商品创建接口只创建草稿并安全初始化公开关系。"""

    def setUp(self):
        self.client = APIClient()
        self.root_user = _create_user("ProductCreateRoot", is_root=True)
        self.client.force_authenticate(self.root_user)
        self.category = ProductCategory.objects.create(name="礼品")
        self.second_category = ProductCategory.objects.create(name="家居")
        self.tag = ProductTag.objects.create(name="新品")
        self.second_tag = ProductTag.objects.create(name="热销")

    def test_minimal_create_uses_uncategorized_and_records_audit_log(self):
        """未选分类时创建草稿并自动关联系统未分类。"""
        response = self.client.post("/api/products/", {}, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        product = Product.objects.get(pk=response.data["id"])
        relation = product.category_relations.select_related(
            "category"
        ).get()
        self.assertEqual(product.status, Product.Status.DRAFT)
        self.assertEqual(product.created_by, self.root_user)
        self.assertEqual(product.updated_by, self.root_user)
        self.assertEqual(
            relation.category.code,
            UNCATEGORIZED_CATEGORY_CODE,
        )
        self.assertEqual(relation.sort_order, 0)
        self.assertEqual(response.data["categories"][0]["code"], "uncategorized")
        log = OperationLog.objects.get(action="products.create")
        self.assertEqual(log.target_type, "product")
        self.assertEqual(log.target_id, str(product.pk))
        self.assertEqual(log.summary, f"新增了商品【商品 {product.pk}】")

    def test_create_preserves_category_order_and_adds_active_tags(self):
        """提交分类顺序决定主分类，启用标签同时建立关系。"""
        response = self.client.post(
            "/api/products/",
            {
                "sku": " SKU-CREATE-001 ",
                "name_zh": "  陶瓷杯  ",
                "name_en": " Ceramic Mug ",
                "length_cm": "12.50",
                "width_cm": "10.00",
                "height_cm": "9.50",
                "weight_g": "350.00",
                "category_ids": [
                    self.second_category.pk,
                    self.category.pk,
                ],
                "tag_ids": [self.tag.pk, self.second_tag.pk],
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        product = Product.objects.get(pk=response.data["id"])
        relations = list(
            product.category_relations.order_by("sort_order")
        )
        self.assertEqual(product.sku, "SKU-CREATE-001")
        self.assertEqual(product.name_zh, "陶瓷杯")
        self.assertEqual(product.length_cm, Decimal("12.50"))
        self.assertEqual(
            [relation.category_id for relation in relations],
            [self.second_category.pk, self.category.pk],
        )
        self.assertEqual(
            set(product.tag_relations.values_list("tag_id", flat=True)),
            {self.tag.pk, self.second_tag.pk},
        )
        self.assertFalse(
            product.category_relations.filter(
                category__code=UNCATEGORIZED_CATEGORY_CODE,
            ).exists()
        )

    def test_create_rejects_duplicate_and_unavailable_relations(self):
        """重复、停用和系统分类标签都不能用于新商品。"""
        inactive_category = ProductCategory.objects.create(
            name="停用分类",
            is_active=False,
        )
        system_category = ProductCategory.objects.get(
            code=UNCATEGORIZED_CATEGORY_CODE,
        )
        inactive_tag = ProductTag.objects.create(
            name="停用标签",
            is_active=False,
        )
        cases = [
            (
                {"category_ids": [self.category.pk, self.category.pk]},
                "category_ids",
            ),
            ({"category_ids": [inactive_category.pk]}, "category_ids"),
            ({"category_ids": [system_category.pk]}, "category_ids"),
            ({"category_ids": [999999]}, "category_ids"),
            ({"tag_ids": [self.tag.pk, self.tag.pk]}, "tag_ids"),
            ({"tag_ids": [inactive_tag.pk]}, "tag_ids"),
            ({"tag_ids": [999999]}, "tag_ids"),
        ]

        for payload, expected_field in cases:
            with self.subTest(payload=payload):
                response = self.client.post(
                    "/api/products/",
                    payload,
                    format="json",
                )
                self.assertEqual(
                    response.status_code,
                    status.HTTP_400_BAD_REQUEST,
                )
                self.assertIn(expected_field, response.data)

        self.assertFalse(Product.objects.exists())

    def test_create_rejects_status_image_and_sensitive_fields(self):
        """后续阶段字段不能被创建接口静默忽略。"""
        cases = [
            ({"status": Product.Status.ACTIVE}, "status"),
            ({"image_ids": [1]}, "image_ids"),
            ({"purchase_cost": "10.00"}, "purchase_cost"),
        ]

        for payload, expected_field in cases:
            with self.subTest(payload=payload):
                response = self.client.post(
                    "/api/products/",
                    payload,
                    format="json",
                )
                self.assertEqual(
                    response.status_code,
                    status.HTTP_400_BAD_REQUEST,
                )
                self.assertIn(expected_field, response.data)

        self.assertFalse(Product.objects.exists())

    def test_create_rejects_case_insensitive_sku_conflict_and_nonpositive_size(self):
        """SKU 不区分大小写唯一，尺寸重量必须为正数。"""
        Product.objects.create(sku="SKU-UNIQUE")

        sku_response = self.client.post(
            "/api/products/",
            {"sku": "sku-unique"},
            format="json",
        )
        size_response = self.client.post(
            "/api/products/",
            {"length_cm": "0.00", "weight_g": "-1.00"},
            format="json",
        )

        self.assertEqual(sku_response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("sku", sku_response.data)
        self.assertEqual(size_response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("length_cm", size_response.data)
        self.assertIn("weight_g", size_response.data)
        self.assertEqual(Product.objects.count(), 1)

    def test_create_without_permission_returns_403_and_audit_log(self):
        """商品创建权限拒绝按商品目标写入失败日志。"""
        ordinary_user = _create_user("NoProductCreate")
        self.client.force_authenticate(ordinary_user)

        response = self.client.post(
            "/api/products/",
            {"name_zh": "无权商品"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        log = OperationLog.objects.get(
            action="products.create",
            result=OperationLog.Result.FAILED,
        )
        self.assertEqual(log.target_type, "product")
        self.assertEqual(log.failure_code, "rbac_permission_denied")
        self.assertFalse(Product.objects.exists())


class ProductCreateServiceTests(TestCase):
    """商品创建服务保证依赖和审计同事务提交。"""

    def setUp(self):
        self.operator = _create_user("ProductServiceRoot", is_root=True)

    @patch(
        "apps.products.services.product_create_service.create_operation_log",
        side_effect=RuntimeError("audit failed"),
    )
    def test_audit_failure_rolls_back_product_and_relations(self, _mock_log):
        """审计日志失败时商品与默认分类关系全部回滚。"""
        with self.assertRaisesMessage(RuntimeError, "audit failed"):
            create_product(
                operator=self.operator,
                name_zh="回滚商品",
            )

        self.assertFalse(Product.objects.exists())
        self.assertFalse(ProductCategoryRelation.objects.exists())
        self.assertFalse(ProductTagRelation.objects.exists())

    def test_missing_uncategorized_returns_stable_business_error(self):
        """系统未分类不可用时不允许创建无分类商品。"""
        ProductCategory.objects.filter(
            code=UNCATEGORIZED_CATEGORY_CODE,
        ).delete()

        with self.assertRaises(ProductManageError) as context:
            create_product(
                operator=self.operator,
                name_zh="无法归类商品",
            )

        self.assertEqual(
            context.exception.code,
            "uncategorized_category_unavailable",
        )
        self.assertFalse(Product.objects.exists())


def _create_user(username, *, is_root=False):
    """创建商品创建接口测试用户。"""
    user = User(
        username=username,
        nickname=username,
        status=User.Status.ACTIVE,
        is_root=is_root,
    )
    user.set_password("SecurePassword123!")
    user.save()
    return user
