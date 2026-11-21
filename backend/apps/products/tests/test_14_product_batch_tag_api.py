"""
-*- coding: utf-8 -*-
@File  : test_14_product_batch_tag_api.py
@Author: 61ackPink
@Time  : 2026/11/21
@Desc  : 商品批量标签添加、移除、空集合和批次日志测试
"""

from unittest.mock import patch
from uuid import UUID, uuid4

from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.audit.models import OperationLog
from apps.products.models import Product, ProductTag, ProductTagRelation
from apps.users.models import User


class ProductBatchTagAPITests(TestCase):
    """批量标签接口逐项修改标签集合并共享批次编号。"""

    def setUp(self):
        self.client = APIClient()
        self.root_user = _create_user("BatchTagRoot", is_root=True)
        self.client.force_authenticate(self.root_user)
        self.first_tag = ProductTag.objects.create(name="批量标签一")
        self.second_tag = ProductTag.objects.create(name="批量标签二")

    def test_add_partial_success_and_batch_logs(self):
        """已有标签自动跳过，新增标签成功，无变化和不存在项失败。"""
        empty_product = self._create_product("SKU-BATCH-TAG-EMPTY", [])
        existing_product = self._create_product(
            "SKU-BATCH-TAG-EXISTING",
            [self.first_tag],
        )
        unchanged_product = self._create_product(
            "SKU-BATCH-TAG-UNCHANGED",
            [self.first_tag, self.second_tag],
        )
        missing_id = 999999

        response = self.client.patch(
            "/api/products/batch/tags/",
            {
                "product_ids": [
                    empty_product.pk,
                    existing_product.pk,
                    unchanged_product.pk,
                    missing_id,
                ],
                "operation": "add",
                "tag_ids": [self.first_tag.pk, self.second_tag.pk],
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
                empty_product.pk,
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
                "product_tags_not_changed",
                "product_not_found",
            ],
        )
        expected_tag_ids = {self.first_tag.pk, self.second_tag.pk}
        self.assertSetEqual(self._tag_ids(empty_product), expected_tag_ids)
        self.assertSetEqual(self._tag_ids(existing_product), expected_tag_ids)
        self.assertSetEqual(self._tag_ids(unchanged_product), expected_tag_ids)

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

    def test_remove_tags_and_allow_empty_collection(self):
        """移除标签不需要回退，最后一个标签可以直接清空。"""
        multiple_product = self._create_product(
            "SKU-BATCH-TAG-REMOVE",
            [self.first_tag, self.second_tag],
        )
        single_product = self._create_product(
            "SKU-BATCH-TAG-CLEAR",
            [self.first_tag],
        )

        response = self.client.patch(
            "/api/products/batch/tags/",
            {
                "product_ids": [multiple_product.pk, single_product.pk],
                "operation": "remove",
                "tag_ids": [self.first_tag.pk],
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["success_count"], 2)
        self.assertSetEqual(
            self._tag_ids(multiple_product),
            {self.second_tag.pk},
        )
        self.assertSetEqual(self._tag_ids(single_product), set())

    def test_remove_unrelated_tag_returns_item_failure(self):
        """商品未关联目标标签时不伪造成功修改。"""
        product = self._create_product(
            "SKU-BATCH-TAG-NOT-CHANGED",
            [self.first_tag],
        )

        response = self.client.patch(
            "/api/products/batch/tags/",
            {
                "product_ids": [product.pk],
                "operation": "remove",
                "tag_ids": [self.second_tag.pk],
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["success_count"], 0)
        self.assertEqual(
            response.data["results"][0]["code"],
            "product_tags_not_changed",
        )
        self.assertSetEqual(self._tag_ids(product), {self.first_tag.pk})

    def test_disabled_tag_can_be_removed_but_not_added(self):
        """停用标签可从旧商品清理，但不能新增到商品。"""
        disabled_tag = ProductTag.objects.create(
            name="已停用批量标签",
            is_active=False,
        )
        product = self._create_product(
            "SKU-BATCH-TAG-DISABLED",
            [disabled_tag],
        )

        add_response = self.client.patch(
            "/api/products/batch/tags/",
            {
                "product_ids": [product.pk],
                "operation": "add",
                "tag_ids": [disabled_tag.pk],
            },
            format="json",
        )
        remove_response = self.client.patch(
            "/api/products/batch/tags/",
            {
                "product_ids": [product.pk],
                "operation": "remove",
                "tag_ids": [disabled_tag.pk],
            },
            format="json",
        )

        self.assertEqual(add_response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            add_response.data["code"],
            "product_tag_unavailable",
        )
        self.assertEqual(remove_response.status_code, status.HTTP_200_OK)
        self.assertSetEqual(self._tag_ids(product), set())

    def test_missing_target_tag_returns_request_error_without_changes(self):
        """批次共用的标签不存在时整次请求返回校验错误。"""
        product = self._create_product(
            "SKU-BATCH-TAG-MISSING-TARGET",
            [self.first_tag],
        )

        response = self.client.patch(
            "/api/products/batch/tags/",
            {
                "product_ids": [product.pk],
                "operation": "remove",
                "tag_ids": [999999],
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["code"], "product_tag_unavailable")
        self.assertEqual(response.data["invalid_tag_ids"], ["999999"])
        self.assertSetEqual(self._tag_ids(product), {self.first_tag.pk})
        self.assertFalse(OperationLog.objects.exists())

    def test_client_batch_id_is_reused_and_missing_id_is_generated(self):
        """合法请求头批次编号复用，缺失时由后端生成 UUID v4。"""
        first_product = self._create_product(
            "SKU-BATCH-TAG-HEADER",
            [self.first_tag],
        )
        second_product = self._create_product(
            "SKU-BATCH-TAG-GENERATED",
            [self.first_tag],
        )
        batch_id = uuid4()

        client_response = self.client.patch(
            "/api/products/batch/tags/",
            {
                "product_ids": [first_product.pk],
                "operation": "add",
                "tag_ids": [self.second_tag.pk],
            },
            format="json",
            HTTP_X_BATCH_ID=str(batch_id),
        )
        generated_response = self.client.patch(
            "/api/products/batch/tags/",
            {
                "product_ids": [second_product.pk],
                "operation": "add",
                "tag_ids": [self.second_tag.pk],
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
                "tag_ids": [self.first_tag.pk],
            },
            {
                "product_ids": [1, 1],
                "operation": "add",
                "tag_ids": [self.first_tag.pk],
            },
            {
                "product_ids": list(range(1, 102)),
                "operation": "add",
                "tag_ids": [self.first_tag.pk],
            },
            {
                "product_ids": [1],
                "operation": "replace",
                "tag_ids": [self.first_tag.pk],
            },
            {
                "product_ids": [1],
                "operation": "add",
                "tag_ids": [],
            },
            {
                "product_ids": [1],
                "operation": "add",
                "tag_ids": [self.first_tag.pk, self.first_tag.pk],
            },
            {
                "product_ids": [1],
                "operation": "add",
                "tag_ids": [self.first_tag.pk],
                "name_zh": "越界字段",
            },
        ]

        for payload in cases:
            with self.subTest(payload=payload):
                response = self.client.patch(
                    "/api/products/batch/tags/",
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
        ordinary_user = _create_user("NoBatchTagPermission")
        self.client.force_authenticate(ordinary_user)
        batch_id = uuid4()

        response = self.client.patch(
            "/api/products/batch/tags/",
            {
                "product_ids": [1],
                "operation": "add",
                "tag_ids": [self.first_tag.pk],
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
        "apps.products.services.product_batch_tag_service."
        "create_operation_log",
        side_effect=RuntimeError("audit failed"),
    )
    def test_unexpected_audit_failure_rolls_back_whole_batch(
        self,
        _mock_log,
    ):
        """系统异常会回滚整个批次，不返回伪造的部分成功。"""
        first_product = self._create_product(
            "SKU-BATCH-TAG-ROLLBACK-1",
            [self.first_tag],
        )
        second_product = self._create_product(
            "SKU-BATCH-TAG-ROLLBACK-2",
            [self.first_tag],
        )

        with self.assertRaisesMessage(RuntimeError, "audit failed"):
            self.client.patch(
                "/api/products/batch/tags/",
                {
                    "product_ids": [first_product.pk, second_product.pk],
                    "operation": "add",
                    "tag_ids": [self.second_tag.pk],
                },
                format="json",
            )

        self.assertSetEqual(self._tag_ids(first_product), {self.first_tag.pk})
        self.assertSetEqual(
            self._tag_ids(second_product),
            {self.first_tag.pk},
        )
        self.assertFalse(OperationLog.objects.exists())

    def _create_product(self, sku, tags):
        """创建带有指定标签集合的商品。"""
        product = Product.objects.create(
            sku=sku,
            name_zh=sku,
            created_by=self.root_user,
            updated_by=self.root_user,
        )
        ProductTagRelation.objects.bulk_create(
            [
                ProductTagRelation(product=product, tag=tag)
                for tag in tags
            ]
        )
        return product

    @staticmethod
    def _tag_ids(product):
        """读取商品当前标签编号集合。"""
        return set(
            product.tag_relations.values_list("tag_id", flat=True)
        )


def _create_user(username, *, is_root=False):
    """创建商品批量标签接口测试用户。"""
    user = User(
        username=username,
        nickname=username,
        status=User.Status.ACTIVE,
        is_root=is_root,
    )
    user.set_password("SecurePassword123!")
    user.save()
    return user
