"""
-*- coding: utf-8 -*-
@File  : test_08_product_status_api.py
@Author: 61ackPink
@Time  : 2026/11/21
@Desc  : 商品状态流转和正常状态完整性测试
"""

from unittest.mock import patch

from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.assets.models import ImageAsset
from apps.audit.models import OperationLog
from apps.audit.services import build_operation_log_presentation
from apps.products.models import (
    Product,
    ProductCategory,
    ProductCategoryRelation,
    ProductImage,
)
from apps.products.models.category import UNCATEGORIZED_CATEGORY_CODE
from apps.products.services import change_product_status
from apps.users.models import User


class ProductStatusAPITests(TestCase):
    """商品状态接口执行受控流转和完整性校验。"""

    def setUp(self):
        self.client = APIClient()
        self.root_user = _create_user("ProductStatusRoot", is_root=True)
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
        self.category = ProductCategory.objects.create(name="可用分类")
        self.image = _create_image_asset("status.jpg", self.root_user)
        self.product = Product.objects.create(
            sku="SKU-STATUS",
            name_zh="状态商品",
            status=Product.Status.DRAFT,
            created_by=self.root_user,
            updated_by=self.root_user,
        )
        ProductCategoryRelation.objects.create(
            product=self.product,
            category=self.category,
            sort_order=0,
        )
        ProductImage.objects.create(
            product=self.product,
            image_asset=self.image,
            sort_order=0,
        )

    def test_draft_can_be_activated_with_complete_information(self):
        """完整草稿可以转为正常并记录状态中文变化。"""
        response = self._change_status(Product.Status.ACTIVE)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], Product.Status.ACTIVE)
        self.product.refresh_from_db()
        self.assertEqual(self.product.status, Product.Status.ACTIVE)
        log = OperationLog.objects.get(action="products.change_status")
        self.assertEqual(
            log.changes["status"],
            {"before": "draft", "after": "active"},
        )
        self.assertEqual(log.summary, "将状态【草稿】修改为【正常】")
        presentation = build_operation_log_presentation(log)
        self.assertEqual(
            presentation["changes"][0]["after"]["label"],
            "正常",
        )

    def test_uncategorized_counts_as_valid_category(self):
        """系统未分类关系满足正常商品的分类要求。"""
        self.product.category_relations.all().delete()
        ProductCategoryRelation.objects.create(
            product=self.product,
            category=self.uncategorized,
            sort_order=0,
        )

        response = self._change_status(Product.Status.ACTIVE)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], Product.Status.ACTIVE)

    def test_activation_returns_all_missing_required_fields_and_audits(self):
        """启用失败稳定返回全部缺失字段并保留草稿。"""
        incomplete = Product.objects.create(status=Product.Status.DRAFT)

        response = self.client.patch(
            f"/api/products/{incomplete.pk}/status/",
            {"status": Product.Status.ACTIVE},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            response.data["code"],
            "product_active_requirements_missing",
        )
        self.assertEqual(
            response.data["missing_fields"],
            ["name_zh", "sku", "categories", "images"],
        )
        incomplete.refresh_from_db()
        self.assertEqual(incomplete.status, Product.Status.DRAFT)
        log = OperationLog.objects.get(
            action="products.change_status",
            result=OperationLog.Result.FAILED,
        )
        self.assertEqual(
            log.failure_code,
            "product_active_requirements_missing",
        )
        self.assertEqual(
            log.changes["missing_fields"],
            ["name_zh", "sku", "categories", "images"],
        )

    def test_active_can_be_disabled_and_reactivated(self):
        """正常商品可以停用，停用商品完整时可以重新启用。"""
        self._change_status(Product.Status.ACTIVE)

        disabled_response = self._change_status(Product.Status.DISABLED)
        active_response = self._change_status(Product.Status.ACTIVE)

        self.assertEqual(disabled_response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            disabled_response.data["status"],
            Product.Status.DISABLED,
        )
        self.assertEqual(active_response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            active_response.data["status"],
            Product.Status.ACTIVE,
        )
        self.assertEqual(
            OperationLog.objects.filter(
                action="products.change_status",
                result=OperationLog.Result.SUCCESS,
            ).count(),
            3,
        )

    def test_draft_cannot_be_disabled_and_same_status_is_rejected(self):
        """不允许跳过正常状态或重复设置相同状态。"""
        invalid_response = self._change_status(Product.Status.DISABLED)
        self.assertEqual(
            invalid_response.data["code"],
            "product_status_transition_invalid",
        )

        self._change_status(Product.Status.ACTIVE)
        unchanged_response = self._change_status(Product.Status.ACTIVE)

        self.assertEqual(
            unchanged_response.data["code"],
            "product_status_not_changed",
        )
        self.assertEqual(
            OperationLog.objects.filter(
                action="products.change_status",
                result=OperationLog.Result.FAILED,
            ).count(),
            2,
        )

    def test_status_endpoint_rejects_draft_missing_and_unknown_fields(self):
        """状态接口只接受 active 或 disabled 单一目标字段。"""
        cases = [
            ({"status": Product.Status.DRAFT}, "status"),
            ({}, "status"),
            (
                {"status": Product.Status.ACTIVE, "name_zh": "越界"},
                "name_zh",
            ),
        ]

        for payload, expected_field in cases:
            with self.subTest(payload=payload):
                response = self.client.patch(
                    f"/api/products/{self.product.pk}/status/",
                    payload,
                    format="json",
                )
                self.assertEqual(
                    response.status_code,
                    status.HTTP_400_BAD_REQUEST,
                )
                self.assertIn(expected_field, response.data)

        self.assertFalse(OperationLog.objects.exists())

    def test_active_product_edits_must_preserve_required_information(self):
        """正常商品可编辑，但不能清空启用所需资料。"""
        self._change_status(Product.Status.ACTIVE)
        OperationLog.objects.all().delete()

        success_response = self.client.patch(
            f"/api/products/{self.product.pk}/",
            {"name_zh": "正常商品新名称"},
            format="json",
        )
        failed_response = self.client.patch(
            f"/api/products/{self.product.pk}/",
            {"name_zh": ""},
            format="json",
        )

        self.assertEqual(success_response.status_code, status.HTTP_200_OK)
        self.assertEqual(failed_response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            failed_response.data["missing_fields"],
            ["name_zh"],
        )
        self.product.refresh_from_db()
        self.assertEqual(self.product.name_zh, "正常商品新名称")

    def test_active_product_images_cannot_be_cleared(self):
        """正常商品可调整图片，但不能清空最后一张图片。"""
        self._change_status(Product.Status.ACTIVE)
        OperationLog.objects.all().delete()
        replacement = _create_image_asset(
            "active-replacement.jpg",
            self.root_user,
        )

        success_response = self.client.put(
            f"/api/products/{self.product.pk}/images/",
            {"image_ids": [replacement.pk]},
            format="json",
        )

        response = self.client.put(
            f"/api/products/{self.product.pk}/images/",
            {"image_ids": []},
            format="json",
        )

        self.assertEqual(success_response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["missing_fields"], ["images"])
        self.assertEqual(
            self.product.image_relations.get().image_asset,
            replacement,
        )
        log = OperationLog.objects.get(
            action="product_images.update",
            result=OperationLog.Result.FAILED,
        )
        self.assertEqual(
            log.failure_code,
            "product_active_requirements_missing",
        )

    def test_status_change_without_permission_returns_403_and_audit_log(self):
        """状态权限拒绝记录商品编号和独立权限编码。"""
        ordinary_user = _create_user("NoProductStatus")
        self.client.force_authenticate(ordinary_user)

        response = self._change_status(Product.Status.ACTIVE)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        log = OperationLog.objects.get(
            action="products.change_status",
            result=OperationLog.Result.FAILED,
        )
        self.assertEqual(log.target_type, "product")
        self.assertEqual(log.target_id, str(self.product.pk))
        self.assertEqual(log.failure_code, "rbac_permission_denied")

    def test_missing_product_returns_404(self):
        """不存在的商品不能修改状态。"""
        response = self.client.patch(
            "/api/products/999999/status/",
            {"status": Product.Status.ACTIVE},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def _change_status(self, target_status):
        """通过状态接口修改当前测试商品。"""
        return self.client.patch(
            f"/api/products/{self.product.pk}/status/",
            {"status": target_status},
            format="json",
        )


class ProductStatusServiceTests(TestCase):
    """商品状态、修改人和日志保持同事务提交。"""

    def setUp(self):
        self.operator = _create_user("StatusServiceRoot", is_root=True)
        self.category = ProductCategory.objects.create(name="事务分类")
        self.image = _create_image_asset("rollback.jpg", self.operator)
        self.product = Product.objects.create(
            sku="SKU-STATUS-ROLLBACK",
            name_zh="状态回滚商品",
            status=Product.Status.DRAFT,
        )
        ProductCategoryRelation.objects.create(
            product=self.product,
            category=self.category,
            sort_order=0,
        )
        ProductImage.objects.create(
            product=self.product,
            image_asset=self.image,
            sort_order=0,
        )

    @patch(
        "apps.products.services.product_status_service.create_operation_log",
        side_effect=RuntimeError("audit failed"),
    )
    def test_audit_failure_rolls_back_status_and_operator(self, _mock_log):
        """日志失败时状态和修改人一起回滚。"""
        with self.assertRaisesMessage(RuntimeError, "audit failed"):
            change_product_status(
                product_id=self.product.pk,
                target_status=Product.Status.ACTIVE,
                operator=self.operator,
            )

        self.product.refresh_from_db()
        self.assertEqual(self.product.status, Product.Status.DRAFT)
        self.assertIsNone(self.product.updated_by)
        self.assertFalse(OperationLog.objects.exists())


def _create_image_asset(filename, uploaded_by):
    """创建不访问真实对象存储的图片资源记录。"""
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
    """创建商品状态接口测试用户。"""
    user = User(
        username=username,
        nickname=username,
        status=User.Status.ACTIVE,
        is_root=is_root,
    )
    user.set_password("SecurePassword123!")
    user.save()
    return user
