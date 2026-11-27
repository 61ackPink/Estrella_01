"""
-*- coding: utf-8 -*-
@File  : test_12_product_batch_status_api.py
@Author: 61ackPink
@Time  : 2026/11/21
@Desc  : 商品批量状态操作、部分成功和批次日志测试
"""

from unittest.mock import patch
from uuid import UUID, uuid4

from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.assets.models import ImageAsset
from apps.audit.models import OperationLog
from apps.products.models import (
    Product,
    ProductCategory,
    ProductCategoryRelation,
    ProductImage,
)
from apps.users.models import User


class ProductBatchStatusAPITests(TestCase):
    """批量状态接口逐项处理业务结果并共享批次编号。"""

    def setUp(self):
        self.client = APIClient()
        self.root_user = _create_user("BatchStatusRoot", is_root=True)
        self.client.force_authenticate(self.root_user)
        self.category = ProductCategory.objects.create(name="批量状态分类")
        self.image = _create_image_asset("batch-status.jpg", self.root_user)

    def test_partial_success_keeps_input_order_and_batch_logs(self):
        """有效项成功，重复状态、非法流转和不存在项分别失败。"""
        active_product = self._create_complete_product(
            "SKU-BATCH-ACTIVE",
            Product.Status.ACTIVE,
        )
        disabled_product = self._create_complete_product(
            "SKU-BATCH-DISABLED",
            Product.Status.DISABLED,
        )
        draft_product = self._create_complete_product(
            "SKU-BATCH-DRAFT",
            Product.Status.DRAFT,
        )
        missing_id = 999999

        response = self.client.patch(
            "/api/products/batch/status/",
            {
                "product_ids": [
                    active_product.pk,
                    disabled_product.pk,
                    draft_product.pk,
                    missing_id,
                ],
                "status": Product.Status.DISABLED,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["requested_count"], 4)
        self.assertEqual(response.data["success_count"], 1)
        self.assertEqual(response.data["failed_count"], 3)
        self.assertEqual(
            [item["product_id"] for item in response.data["results"]],
            [
                active_product.pk,
                disabled_product.pk,
                draft_product.pk,
                missing_id,
            ],
        )
        self.assertEqual(
            [item["code"] for item in response.data["results"]],
            [
                "",
                "product_status_not_changed",
                "product_status_transition_invalid",
                "product_not_found",
            ],
        )
        active_product.refresh_from_db()
        disabled_product.refresh_from_db()
        draft_product.refresh_from_db()
        self.assertEqual(active_product.status, Product.Status.DISABLED)
        self.assertEqual(disabled_product.status, Product.Status.DISABLED)
        self.assertEqual(draft_product.status, Product.Status.DRAFT)

        batch_id = UUID(response.data["batch_id"])
        logs = OperationLog.objects.filter(
            action="products.change_status",
        )
        self.assertEqual(logs.count(), 4)
        self.assertSetEqual(
            set(logs.values_list("batch_id", flat=True)),
            {batch_id},
        )
        missing_log = logs.get(target_id=str(missing_id))
        self.assertEqual(missing_log.failure_code, "product_not_found")

    def test_batch_activation_validates_each_product_requirements(self):
        """完整草稿和停用商品可启用，不完整商品返回缺失字段。"""
        draft_product = self._create_complete_product(
            "SKU-BATCH-DRAFT-ACTIVE",
            Product.Status.DRAFT,
        )
        disabled_product = self._create_complete_product(
            "SKU-BATCH-REACTIVE",
            Product.Status.DISABLED,
        )
        incomplete_product = Product.objects.create(
            status=Product.Status.DRAFT,
        )

        response = self.client.patch(
            "/api/products/batch/status/",
            {
                "product_ids": [
                    draft_product.pk,
                    disabled_product.pk,
                    incomplete_product.pk,
                ],
                "status": Product.Status.ACTIVE,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["success_count"], 2)
        self.assertEqual(response.data["failed_count"], 1)
        failed_result = response.data["results"][2]
        self.assertEqual(
            failed_result["code"],
            "product_active_requirements_missing",
        )
        self.assertEqual(
            failed_result["details"]["missing_fields"],
            ["name_zh", "sku", "categories", "images"],
        )
        incomplete_product.refresh_from_db()
        self.assertEqual(incomplete_product.status, Product.Status.DRAFT)

    def test_all_business_failures_still_return_processed_result(self):
        """合法批量请求即使全部失败也返回逐项业务结果。"""
        draft_product = self._create_complete_product(
            "SKU-BATCH-ALL-FAILED",
            Product.Status.DRAFT,
        )

        response = self.client.patch(
            "/api/products/batch/status/",
            {
                "product_ids": [draft_product.pk, 999999],
                "status": Product.Status.DISABLED,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["success_count"], 0)
        self.assertEqual(response.data["failed_count"], 2)
        self.assertEqual(
            [item["result"] for item in response.data["results"]],
            [OperationLog.Result.FAILED, OperationLog.Result.FAILED],
        )

    def test_valid_client_batch_id_is_reused(self):
        """合法请求头批次编号进入响应和全部单项日志。"""
        product = self._create_complete_product(
            "SKU-BATCH-HEADER",
            Product.Status.ACTIVE,
        )
        batch_id = uuid4()

        response = self.client.patch(
            "/api/products/batch/status/",
            {
                "product_ids": [product.pk],
                "status": Product.Status.DISABLED,
            },
            format="json",
            HTTP_X_BATCH_ID=str(batch_id),
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(UUID(response.data["batch_id"]), batch_id)
        self.assertEqual(
            OperationLog.objects.get().batch_id,
            batch_id,
        )

    def test_invalid_or_missing_batch_id_is_replaced(self):
        """无效或缺失的客户端批次编号由后端生成 UUID v4。"""
        first_product = self._create_complete_product(
            "SKU-BATCH-GENERATED-1",
            Product.Status.ACTIVE,
        )
        second_product = self._create_complete_product(
            "SKU-BATCH-GENERATED-2",
            Product.Status.ACTIVE,
        )

        missing_response = self.client.patch(
            "/api/products/batch/status/",
            {
                "product_ids": [first_product.pk],
                "status": Product.Status.DISABLED,
            },
            format="json",
        )
        invalid_response = self.client.patch(
            "/api/products/batch/status/",
            {
                "product_ids": [second_product.pk],
                "status": Product.Status.DISABLED,
            },
            format="json",
            HTTP_X_BATCH_ID="not-a-uuid",
        )

        generated_ids = {
            UUID(missing_response.data["batch_id"]),
            UUID(invalid_response.data["batch_id"]),
        }
        self.assertEqual(len(generated_ids), 2)
        self.assertTrue(all(item.version == 4 for item in generated_ids))

    def test_request_level_validation_returns_400_without_logs(self):
        """空数组、重复编号、数量超限和越界字段属于请求错误。"""
        cases = [
            {"product_ids": [], "status": Product.Status.ACTIVE},
            {"product_ids": [1, 1], "status": Product.Status.ACTIVE},
            {
                "product_ids": list(range(1, 102)),
                "status": Product.Status.ACTIVE,
            },
            {"product_ids": [1], "status": Product.Status.DRAFT},
            {
                "product_ids": [1],
                "status": Product.Status.ACTIVE,
                "name_zh": "越界字段",
            },
        ]

        for payload in cases:
            with self.subTest(payload=payload):
                response = self.client.patch(
                    "/api/products/batch/status/",
                    payload,
                    format="json",
                )
                self.assertEqual(
                    response.status_code,
                    status.HTTP_400_BAD_REQUEST,
                )

        self.assertFalse(OperationLog.objects.exists())

    def test_permission_denial_keeps_client_batch_id(self):
        """高风险权限拒绝使用现有机制记录批次编号。"""
        ordinary_user = _create_user("NoBatchStatusPermission")
        self.client.force_authenticate(ordinary_user)
        batch_id = uuid4()

        response = self.client.patch(
            "/api/products/batch/status/",
            {
                "product_ids": [1],
                "status": Product.Status.ACTIVE,
            },
            format="json",
            HTTP_X_BATCH_ID=str(batch_id),
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        log = OperationLog.objects.get(
            action="products.change_status",
            result=OperationLog.Result.FAILED,
        )
        self.assertEqual(log.batch_id, batch_id)
        self.assertEqual(log.failure_code, "rbac_permission_denied")
        self.assertEqual(log.target_type, "product")
        self.assertEqual(log.target_id, "")

    @patch(
        "apps.products.services.product_status_service.create_operation_log",
        side_effect=RuntimeError("audit failed"),
    )
    def test_unexpected_audit_failure_rolls_back_whole_batch(
        self,
        _mock_log,
    ):
        """系统异常不返回伪造部分结果，已处理商品也整体回滚。"""
        first_product = self._create_complete_product(
            "SKU-BATCH-ROLLBACK-1",
            Product.Status.ACTIVE,
        )
        second_product = self._create_complete_product(
            "SKU-BATCH-ROLLBACK-2",
            Product.Status.ACTIVE,
        )

        with self.assertRaisesMessage(RuntimeError, "audit failed"):
            self.client.patch(
                "/api/products/batch/status/",
                {
                    "product_ids": [first_product.pk, second_product.pk],
                    "status": Product.Status.DISABLED,
                },
                format="json",
            )

        first_product.refresh_from_db()
        second_product.refresh_from_db()
        self.assertEqual(first_product.status, Product.Status.ACTIVE)
        self.assertEqual(second_product.status, Product.Status.ACTIVE)
        self.assertFalse(OperationLog.objects.exists())

    def _create_complete_product(self, sku, product_status):
        """创建满足启用完整性要求的商品。"""
        product = Product.objects.create(
            sku=sku,
            name_zh=sku,
            status=product_status,
            created_by=self.root_user,
            updated_by=self.root_user,
        )
        ProductCategoryRelation.objects.create(
            product=product,
            category=self.category,
            sort_order=0,
        )
        ProductImage.objects.create(
            product=product,
            image_asset=self.image,
            sort_order=0,
        )
        return product


def _create_image_asset(filename, uploaded_by):
    """创建不访问真实对象存储的公共图片资源。"""
    return ImageAsset.objects.create(
        file=f"assets/images/2026/11/{filename}",
        original_filename=filename,
        image_format=ImageAsset.Format.JPEG,
        mime_type="image/jpeg",
        file_size=1024,
        width=800,
        height=800,
        uploaded_by=uploaded_by,
    )


def _create_user(username, *, is_root=False):
    """创建商品批量状态接口测试用户。"""
    user = User(
        username=username,
        nickname=username,
        status=User.Status.ACTIVE,
        is_root=is_root,
    )
    user.set_password("SecurePassword123!")
    user.save()
    return user
