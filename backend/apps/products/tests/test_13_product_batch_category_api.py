"""
-*- coding: utf-8 -*-
@File  : test_13_product_batch_category_api.py
@Author: 61ackPink
@Time  : 2026/11/21
@Desc  : 商品批量分类添加、移除、回退和批次日志测试
"""

from unittest.mock import patch
from uuid import UUID, uuid4

from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.audit.models import OperationLog
from apps.products.models import (
    Product,
    ProductCategory,
    ProductCategoryRelation,
)
from apps.products.models.category import UNCATEGORIZED_CATEGORY_CODE
from apps.users.models import User


class ProductBatchCategoryAPITests(TestCase):
    """批量分类接口逐项修改有序关系并共享批次编号。"""

    def setUp(self):
        self.client = APIClient()
        self.root_user = _create_user("BatchCategoryRoot", is_root=True)
        self.client.force_authenticate(self.root_user)
        self.uncategorized = ProductCategory.objects.get(
            code=UNCATEGORIZED_CATEGORY_CODE,
        )
        self.first_category = ProductCategory.objects.create(
            name="批量分类一",
        )
        self.second_category = ProductCategory.objects.create(
            name="批量分类二",
        )

    def test_add_partial_success_preserves_order_and_batch_logs(self):
        """新增分类移除未分类、保留主分类并逐项返回业务结果。"""
        uncategorized_product = self._create_product(
            "SKU-BATCH-CATEGORY-UNCATEGORIZED",
            [self.uncategorized],
        )
        existing_product = self._create_product(
            "SKU-BATCH-CATEGORY-EXISTING",
            [self.first_category],
        )
        unchanged_product = self._create_product(
            "SKU-BATCH-CATEGORY-UNCHANGED",
            [self.first_category, self.second_category],
        )
        missing_id = 999999

        response = self.client.patch(
            "/api/products/batch/categories/",
            {
                "product_ids": [
                    uncategorized_product.pk,
                    existing_product.pk,
                    unchanged_product.pk,
                    missing_id,
                ],
                "operation": "add",
                "category_ids": [
                    self.first_category.pk,
                    self.second_category.pk,
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["requested_count"], 4)
        self.assertEqual(response.data["success_count"], 2)
        self.assertEqual(response.data["failed_count"], 2)
        self.assertEqual(
            [item["product_id"] for item in response.data["results"]],
            [
                uncategorized_product.pk,
                existing_product.pk,
                unchanged_product.pk,
                missing_id,
            ],
        )
        self.assertEqual(
            [item["code"] for item in response.data["results"]],
            [
                "",
                "",
                "product_categories_not_changed",
                "product_not_found",
            ],
        )
        self.assertEqual(
            self._category_ids(uncategorized_product),
            [self.first_category.pk, self.second_category.pk],
        )
        self.assertEqual(
            self._category_ids(existing_product),
            [self.first_category.pk, self.second_category.pk],
        )
        self.assertEqual(
            self._category_ids(unchanged_product),
            [self.first_category.pk, self.second_category.pk],
        )

        batch_id = UUID(response.data["batch_id"])
        logs = OperationLog.objects.filter(action="products.update")
        self.assertEqual(logs.count(), 4)
        self.assertSetEqual(
            set(logs.values_list("batch_id", flat=True)),
            {batch_id},
        )
        self.assertEqual(
            logs.get(target_id=str(missing_id)).failure_code,
            "product_not_found",
        )

    def test_remove_primary_promotes_next_and_last_uses_uncategorized(self):
        """移除主分类后第二项递补，移除最后一项后回退未分类。"""
        multiple_product = self._create_product(
            "SKU-BATCH-CATEGORY-PROMOTE",
            [self.first_category, self.second_category],
        )
        single_product = self._create_product(
            "SKU-BATCH-CATEGORY-FALLBACK",
            [self.first_category],
        )

        response = self.client.patch(
            "/api/products/batch/categories/",
            {
                "product_ids": [multiple_product.pk, single_product.pk],
                "operation": "remove",
                "category_ids": [self.first_category.pk],
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["success_count"], 2)
        self.assertEqual(
            self._category_ids(multiple_product),
            [self.second_category.pk],
        )
        self.assertEqual(
            self._category_ids(single_product),
            [self.uncategorized.pk],
        )
        self.assertEqual(
            list(
                multiple_product.category_relations.values_list(
                    "sort_order",
                    flat=True,
                )
            ),
            [0],
        )

    def test_remove_unrelated_category_returns_item_failure(self):
        """商品未关联目标分类时不伪造成功修改。"""
        product = self._create_product(
            "SKU-BATCH-CATEGORY-NOT-CHANGED",
            [self.first_category],
        )

        response = self.client.patch(
            "/api/products/batch/categories/",
            {
                "product_ids": [product.pk],
                "operation": "remove",
                "category_ids": [self.second_category.pk],
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["success_count"], 0)
        self.assertEqual(
            response.data["results"][0]["code"],
            "product_categories_not_changed",
        )
        self.assertEqual(
            self._category_ids(product),
            [self.first_category.pk],
        )

    def test_disabled_category_can_be_removed_but_not_added(self):
        """停用分类可从旧商品清理，但不能新增到商品。"""
        disabled_category = ProductCategory.objects.create(
            name="已停用批量分类",
            is_active=False,
        )
        product = self._create_product(
            "SKU-BATCH-CATEGORY-DISABLED",
            [disabled_category],
        )

        add_response = self.client.patch(
            "/api/products/batch/categories/",
            {
                "product_ids": [product.pk],
                "operation": "add",
                "category_ids": [disabled_category.pk],
            },
            format="json",
        )
        remove_response = self.client.patch(
            "/api/products/batch/categories/",
            {
                "product_ids": [product.pk],
                "operation": "remove",
                "category_ids": [disabled_category.pk],
            },
            format="json",
        )

        self.assertEqual(add_response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            add_response.data["code"],
            "product_category_unavailable",
        )
        self.assertEqual(remove_response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            self._category_ids(product),
            [self.uncategorized.pk],
        )

    def test_missing_uncategorized_rolls_back_item_and_records_failure(self):
        """最后分类无法安全回退时保留原关系并记录失败。"""
        product = self._create_product(
            "SKU-BATCH-CATEGORY-NO-FALLBACK",
            [self.first_category],
        )
        self.uncategorized.delete()

        response = self.client.patch(
            "/api/products/batch/categories/",
            {
                "product_ids": [product.pk],
                "operation": "remove",
                "category_ids": [self.first_category.pk],
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["success_count"], 0)
        self.assertEqual(
            response.data["results"][0]["code"],
            "uncategorized_category_unavailable",
        )
        self.assertEqual(
            self._category_ids(product),
            [self.first_category.pk],
        )
        log = OperationLog.objects.get(action="products.update")
        self.assertEqual(
            log.failure_code,
            "uncategorized_category_unavailable",
        )

    def test_client_batch_id_is_reused_and_missing_id_is_generated(self):
        """合法请求头批次编号复用，缺失时由后端生成 UUID v4。"""
        first_product = self._create_product(
            "SKU-BATCH-CATEGORY-HEADER",
            [self.first_category],
        )
        second_product = self._create_product(
            "SKU-BATCH-CATEGORY-GENERATED",
            [self.first_category],
        )
        batch_id = uuid4()

        client_response = self.client.patch(
            "/api/products/batch/categories/",
            {
                "product_ids": [first_product.pk],
                "operation": "add",
                "category_ids": [self.second_category.pk],
            },
            format="json",
            HTTP_X_BATCH_ID=str(batch_id),
        )
        generated_response = self.client.patch(
            "/api/products/batch/categories/",
            {
                "product_ids": [second_product.pk],
                "operation": "add",
                "category_ids": [self.second_category.pk],
            },
            format="json",
        )

        self.assertEqual(UUID(client_response.data["batch_id"]), batch_id)
        generated_id = UUID(generated_response.data["batch_id"])
        self.assertEqual(generated_id.version, 4)
        self.assertNotEqual(generated_id, batch_id)

    def test_request_level_validation_returns_400_without_logs(self):
        """空数组、重复编号、数量超限和越界字段属于请求错误。"""
        cases = [
            {
                "product_ids": [],
                "operation": "add",
                "category_ids": [self.first_category.pk],
            },
            {
                "product_ids": [1, 1],
                "operation": "add",
                "category_ids": [self.first_category.pk],
            },
            {
                "product_ids": list(range(1, 102)),
                "operation": "add",
                "category_ids": [self.first_category.pk],
            },
            {
                "product_ids": [1],
                "operation": "replace",
                "category_ids": [self.first_category.pk],
            },
            {
                "product_ids": [1],
                "operation": "add",
                "category_ids": [],
            },
            {
                "product_ids": [1],
                "operation": "add",
                "category_ids": [
                    self.first_category.pk,
                    self.first_category.pk,
                ],
            },
            {
                "product_ids": [1],
                "operation": "add",
                "category_ids": [self.uncategorized.pk],
            },
            {
                "product_ids": [1],
                "operation": "remove",
                "category_ids": [self.uncategorized.pk],
            },
            {
                "product_ids": [1],
                "operation": "add",
                "category_ids": [self.first_category.pk],
                "name_zh": "越界字段",
            },
        ]

        for payload in cases:
            with self.subTest(payload=payload):
                response = self.client.patch(
                    "/api/products/batch/categories/",
                    payload,
                    format="json",
                )
                self.assertEqual(
                    response.status_code,
                    status.HTTP_400_BAD_REQUEST,
                )

        self.assertFalse(OperationLog.objects.exists())

    def test_permission_denial_keeps_client_batch_id(self):
        """权限拒绝按 products.update 写入批次失败日志。"""
        ordinary_user = _create_user("NoBatchCategoryPermission")
        self.client.force_authenticate(ordinary_user)
        batch_id = uuid4()

        response = self.client.patch(
            "/api/products/batch/categories/",
            {
                "product_ids": [1],
                "operation": "add",
                "category_ids": [self.first_category.pk],
            },
            format="json",
            HTTP_X_BATCH_ID=str(batch_id),
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        log = OperationLog.objects.get(
            action="products.update",
            result=OperationLog.Result.FAILED,
        )
        self.assertEqual(log.batch_id, batch_id)
        self.assertEqual(log.failure_code, "rbac_permission_denied")
        self.assertEqual(log.target_type, "product")

    @patch(
        "apps.products.services.product_batch_category_service."
        "create_operation_log",
        side_effect=RuntimeError("audit failed"),
    )
    def test_unexpected_audit_failure_rolls_back_whole_batch(
        self,
        _mock_log,
    ):
        """系统异常会回滚整个批次，不返回伪造的部分成功。"""
        first_product = self._create_product(
            "SKU-BATCH-CATEGORY-ROLLBACK-1",
            [self.first_category],
        )
        second_product = self._create_product(
            "SKU-BATCH-CATEGORY-ROLLBACK-2",
            [self.first_category],
        )

        with self.assertRaisesMessage(RuntimeError, "audit failed"):
            self.client.patch(
                "/api/products/batch/categories/",
                {
                    "product_ids": [first_product.pk, second_product.pk],
                    "operation": "add",
                    "category_ids": [self.second_category.pk],
                },
                format="json",
            )

        self.assertEqual(
            self._category_ids(first_product),
            [self.first_category.pk],
        )
        self.assertEqual(
            self._category_ids(second_product),
            [self.first_category.pk],
        )
        self.assertFalse(OperationLog.objects.exists())

    def _create_product(self, sku, categories):
        """创建带有指定有序分类关系的商品。"""
        product = Product.objects.create(
            sku=sku,
            name_zh=sku,
            created_by=self.root_user,
            updated_by=self.root_user,
        )
        ProductCategoryRelation.objects.bulk_create(
            [
                ProductCategoryRelation(
                    product=product,
                    category=category,
                    sort_order=sort_order,
                )
                for sort_order, category in enumerate(categories)
            ]
        )
        return product

    @staticmethod
    def _category_ids(product):
        """读取商品当前有序分类编号。"""
        return list(
            product.category_relations.order_by(
                "sort_order",
                "id",
            ).values_list("category_id", flat=True)
        )


def _create_user(username, *, is_root=False):
    """创建商品批量分类接口测试用户。"""
    user = User(
        username=username,
        nickname=username,
        status=User.Status.ACTIVE,
        is_root=is_root,
    )
    user.set_password("SecurePassword123!")
    user.save()
    return user
