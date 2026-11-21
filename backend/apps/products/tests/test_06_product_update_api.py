"""
-*- coding: utf-8 -*-
@File  : test_06_product_update_api.py
@Author: 61ackPink
@Time  : 2026/11/21
@Desc  : 商品草稿修改接口和事务规则测试
"""

from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.audit.models import OperationLog
from apps.audit.services import (
    build_operation_log_presentation,
    get_operation_log_module_name,
)
from apps.products.models import (
    Product,
    ProductCategory,
    ProductCategoryRelation,
    ProductTag,
    ProductTagRelation,
)
from apps.products.models.category import UNCATEGORIZED_CATEGORY_CODE
from apps.products.services import update_product
from apps.users.models import User


class ProductUpdateAPITests(TestCase):
    """商品修改接口只允许安全更新草稿普通信息。"""

    def setUp(self):
        self.client = APIClient()
        self.root_user = _create_user("ProductUpdateRoot", is_root=True)
        self.client.force_authenticate(self.root_user)
        self.uncategorized, _created = ProductCategory.objects.get_or_create(
            code=UNCATEGORIZED_CATEGORY_CODE,
            defaults={
                "name": "未分类",
                "description": "商品未选择其他分类时使用的系统分类。",
                "is_system": True,
                "is_active": True,
            },
        )
        self.category = ProductCategory.objects.create(name="礼品")
        self.second_category = ProductCategory.objects.create(name="家居")
        self.tag = ProductTag.objects.create(name="新品")
        self.second_tag = ProductTag.objects.create(name="热销")
        self.product = Product.objects.create(
            sku="SKU-OLD",
            name_zh="旧商品",
            status=Product.Status.DRAFT,
            created_by=self.root_user,
            updated_by=self.root_user,
        )
        ProductCategoryRelation.objects.create(
            product=self.product,
            category=self.category,
            sort_order=0,
        )
        ProductTagRelation.objects.create(
            product=self.product,
            tag=self.tag,
        )

    def test_update_ordinary_fields_categories_tags_and_audit_log(self):
        """普通字段和关系在同一请求中修改并返回完整详情。"""
        operator = _create_user("ProductEditor", is_root=True)
        self.client.force_authenticate(operator)

        response = self.client.patch(
            f"/api/products/{self.product.pk}/",
            {
                "sku": " SKU-NEW ",
                "name_zh": " 新商品 ",
                "name_en": " New Product ",
                "description_zh": " 新描述 ",
                "length_cm": "12.50",
                "weight_g": "350.00",
                "category_ids": [
                    self.second_category.pk,
                    self.category.pk,
                ],
                "tag_ids": [self.second_tag.pk],
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.product.refresh_from_db()
        self.assertEqual(self.product.sku, "SKU-NEW")
        self.assertEqual(self.product.name_zh, "新商品")
        self.assertEqual(self.product.name_en, "New Product")
        self.assertEqual(self.product.length_cm, Decimal("12.50"))
        self.assertEqual(self.product.updated_by, operator)
        self.assertEqual(
            list(
                self.product.category_relations.order_by(
                    "sort_order"
                ).values_list("category_id", flat=True)
            ),
            [self.second_category.pk, self.category.pk],
        )
        self.assertEqual(
            list(
                self.product.tag_relations.values_list("tag_id", flat=True)
            ),
            [self.second_tag.pk],
        )
        self.assertEqual(
            response.data["primary_category"]["id"],
            self.second_category.pk,
        )
        log = OperationLog.objects.get(action="products.update")
        self.assertEqual(log.target_type, "product")
        self.assertIn("sku", log.changes)
        self.assertIn("categories", log.changes)
        self.assertIn("tags", log.changes)
        self.assertEqual(get_operation_log_module_name(log), "商品管理")
        presentation = build_operation_log_presentation(log)
        labels = {
            item["field"]: item["label"]
            for item in presentation["changes"]
        }
        self.assertEqual(labels["sku"], "内部 SKU")
        self.assertEqual(labels["categories"], "商品分类")

    def test_omitted_relations_remain_unchanged(self):
        """只修改普通字段时分类和标签关系保持不变。"""
        response = self.client.patch(
            f"/api/products/{self.product.pk}/",
            {"name_zh": "更新名称"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            self.product.category_relations.get().category,
            self.category,
        )
        self.assertEqual(self.product.tag_relations.get().tag, self.tag)

    def test_empty_relations_use_uncategorized_and_clear_tags(self):
        """清空分类时回退未分类，清空标签时直接解除关系。"""
        response = self.client.patch(
            f"/api/products/{self.product.pk}/",
            {"category_ids": [], "tag_ids": []},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        relation = self.product.category_relations.select_related(
            "category"
        ).get()
        self.assertEqual(relation.category, self.uncategorized)
        self.assertEqual(relation.sort_order, 0)
        self.assertFalse(self.product.tag_relations.exists())

    def test_update_rejects_duplicate_and_unavailable_relations(self):
        """重复、停用、系统和不存在的关系编号不能提交。"""
        inactive_category = ProductCategory.objects.create(
            name="停用分类",
            is_active=False,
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
            ({"category_ids": [self.uncategorized.pk]}, "category_ids"),
            ({"category_ids": [999999]}, "category_ids"),
            ({"tag_ids": [self.tag.pk, self.tag.pk]}, "tag_ids"),
            ({"tag_ids": [inactive_tag.pk]}, "tag_ids"),
            ({"tag_ids": [999999]}, "tag_ids"),
        ]

        for payload, expected_field in cases:
            with self.subTest(payload=payload):
                response = self.client.patch(
                    f"/api/products/{self.product.pk}/",
                    payload,
                    format="json",
                )
                self.assertEqual(
                    response.status_code,
                    status.HTTP_400_BAD_REQUEST,
                )
                self.assertIn(expected_field, response.data)

        self.assertEqual(
            self.product.category_relations.get().category,
            self.category,
        )
        self.assertEqual(self.product.tag_relations.get().tag, self.tag)

    def test_update_rejects_conflicts_invalid_values_and_future_fields(self):
        """SKU、数值和后续阶段字段继续执行明确校验。"""
        Product.objects.create(sku="SKU-USED")
        cases = [
            ({"sku": "sku-used"}, "sku"),
            ({"length_cm": "0.00"}, "length_cm"),
            ({"status": Product.Status.ACTIVE}, "status"),
            ({"image_ids": [1]}, "image_ids"),
            ({"purchase_cost": "10.00"}, "purchase_cost"),
        ]

        for payload, expected_field in cases:
            with self.subTest(payload=payload):
                response = self.client.patch(
                    f"/api/products/{self.product.pk}/",
                    payload,
                    format="json",
                )
                self.assertEqual(
                    response.status_code,
                    status.HTTP_400_BAD_REQUEST,
                )
                self.assertIn(expected_field, response.data)

    def test_update_rejects_empty_and_unchanged_requests(self):
        """空请求和归一化后没有变化的请求不能写日志。"""
        empty_response = self.client.patch(
            f"/api/products/{self.product.pk}/",
            {},
            format="json",
        )
        unchanged_response = self.client.patch(
            f"/api/products/{self.product.pk}/",
            {"name_zh": " 旧商品 "},
            format="json",
        )

        self.assertEqual(
            empty_response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            unchanged_response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            unchanged_response.data["code"],
            "product_not_changed",
        )
        self.assertFalse(OperationLog.objects.exists())

    def test_missing_uncategorized_rejects_clear_and_preserves_relations(self):
        """未分类缺失时清空分类失败并保留原分类关系。"""
        self.uncategorized.delete()

        response = self.client.patch(
            f"/api/products/{self.product.pk}/",
            {"category_ids": []},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            response.data["code"],
            "uncategorized_category_unavailable",
        )
        self.assertEqual(
            self.product.category_relations.get().category,
            self.category,
        )
        log = OperationLog.objects.get(
            action="products.update",
            result=OperationLog.Result.FAILED,
        )
        self.assertEqual(
            log.failure_code,
            "uncategorized_category_unavailable",
        )

    def test_active_incomplete_update_is_rejected_and_audited(self):
        """正常商品修改后资料不完整时回滚并记录失败。"""
        self.product.status = Product.Status.ACTIVE
        self.product.save(update_fields=["status", "updated_at"])

        response = self.client.patch(
            f"/api/products/{self.product.pk}/",
            {"name_zh": "更新名称"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            response.data["code"],
            "product_active_requirements_missing",
        )
        self.assertEqual(response.data["missing_fields"], ["images"])
        self.product.refresh_from_db()
        self.assertEqual(self.product.name_zh, "旧商品")
        log = OperationLog.objects.get(
            action="products.update",
            result=OperationLog.Result.FAILED,
        )
        self.assertEqual(
            log.failure_code,
            "product_active_requirements_missing",
        )
        self.assertEqual(log.changes["attempted_fields"], ["name_zh"])

    def test_disabled_product_can_update_incomplete_fields(self):
        """停用商品可以清空普通必填资料并继续维护。"""
        self.product.status = Product.Status.DISABLED
        self.product.save(update_fields=["status", "updated_at"])

        response = self.client.patch(
            f"/api/products/{self.product.pk}/",
            {"sku": "", "name_zh": ""},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.product.refresh_from_db()
        self.assertIsNone(self.product.sku)
        self.assertEqual(self.product.name_zh, "")

    def test_update_without_permission_returns_403_and_audit_log(self):
        """商品修改权限拒绝记录商品编号和所需权限。"""
        ordinary_user = _create_user("NoProductUpdate")
        self.client.force_authenticate(ordinary_user)

        response = self.client.patch(
            f"/api/products/{self.product.pk}/",
            {"name_zh": "无权修改"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        log = OperationLog.objects.get(
            action="products.update",
            result=OperationLog.Result.FAILED,
        )
        self.assertEqual(log.target_type, "product")
        self.assertEqual(log.target_id, str(self.product.pk))
        self.assertEqual(log.failure_code, "rbac_permission_denied")


class ProductUpdateServiceTests(TestCase):
    """商品修改服务保证主档、关系和日志同事务提交。"""

    def setUp(self):
        self.operator = _create_user("ProductService", is_root=True)
        self.category = ProductCategory.objects.create(name="原分类")
        self.new_category = ProductCategory.objects.create(name="新分类")
        self.product = Product.objects.create(
            sku="SKU-ROLLBACK",
            name_zh="回滚前",
            status=Product.Status.DRAFT,
            updated_by=self.operator,
        )
        ProductCategoryRelation.objects.create(
            product=self.product,
            category=self.category,
            sort_order=0,
        )

    @patch(
        "apps.products.services.product_update_service.create_operation_log",
        side_effect=RuntimeError("audit failed"),
    )
    def test_audit_failure_rolls_back_product_and_relations(self, _mock_log):
        """日志失败时普通字段和分类替换全部回滚。"""
        with self.assertRaisesMessage(RuntimeError, "audit failed"):
            update_product(
                product_id=self.product.pk,
                operator=self.operator,
                name_zh="回滚后",
                category_ids=[self.new_category.pk],
            )

        self.product.refresh_from_db()
        self.assertEqual(self.product.name_zh, "回滚前")
        relation = self.product.category_relations.get()
        self.assertEqual(relation.category, self.category)
        self.assertFalse(OperationLog.objects.exists())


def _create_user(username, *, is_root=False):
    """创建商品修改接口测试用户。"""
    user = User(
        username=username,
        nickname=username,
        status=User.Status.ACTIVE,
        is_root=is_root,
    )
    user.set_password("SecurePassword123!")
    user.save()
    return user
