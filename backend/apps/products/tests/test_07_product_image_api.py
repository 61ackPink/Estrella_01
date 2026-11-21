"""
-*- coding: utf-8 -*-
@File  : test_07_product_image_api.py
@Author: 61ackPink
@Time  : 2026/11/21
@Desc  : 草稿商品图片关系和主图排序接口测试
"""

from unittest.mock import patch

from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.assets.exceptions import ImageAssetManageError
from apps.assets.models import ImageAsset
from apps.assets.services import delete_image_asset
from apps.audit.models import OperationLog
from apps.audit.services import build_operation_log_presentation
from apps.products.models import Product, ProductImage
from apps.products.services import replace_product_images
from apps.users.models import User


class ProductImageAPITests(TestCase):
    """商品图片接口使用已有资源维护有序关系和主图。"""

    def setUp(self):
        self.client = APIClient()
        self.root_user = _create_user("ProductImageRoot", is_root=True)
        self.client.force_authenticate(self.root_user)
        self.product = Product.objects.create(
            sku="SKU-IMAGE",
            name_zh="图片商品",
            status=Product.Status.DRAFT,
            created_by=self.root_user,
            updated_by=self.root_user,
        )
        self.first_image = _create_image_asset(
            "first.jpg",
            self.root_user,
        )
        self.second_image = _create_image_asset(
            "second.jpg",
            self.root_user,
        )
        self.third_image = _create_image_asset(
            "third.jpg",
            self.root_user,
        )
        ProductImage.objects.create(
            product=self.product,
            image_asset=self.first_image,
            sort_order=0,
        )

    def test_replace_images_preserves_order_and_sets_primary_image(self):
        """提交顺序保存为关系顺序，第一张自动成为主图。"""
        operator = _create_user("ProductImageEditor", is_root=True)
        self.client.force_authenticate(operator)

        response = self.client.put(
            f"/api/products/{self.product.pk}/images/",
            {
                "image_ids": [
                    self.second_image.pk,
                    self.third_image.pk,
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        relations = list(
            self.product.image_relations.order_by("sort_order")
        )
        self.assertEqual(
            [relation.image_asset_id for relation in relations],
            [self.second_image.pk, self.third_image.pk],
        )
        self.assertEqual(
            [relation.sort_order for relation in relations],
            [0, 1],
        )
        self.product.refresh_from_db()
        self.assertEqual(self.product.updated_by, operator)
        self.assertEqual(
            response.data["primary_image"]["id"],
            self.second_image.pk,
        )
        self.assertTrue(response.data["images"][0]["is_primary"])
        log = OperationLog.objects.get(action="product_images.update")
        self.assertEqual(log.target_type, "product")
        self.assertEqual(
            log.changes["images"]["before"][0]["id"],
            self.first_image.pk,
        )
        presentation = build_operation_log_presentation(log)
        self.assertEqual(presentation["changes"][0]["label"], "商品图片")

    def test_reordering_existing_images_changes_primary_image(self):
        """只调整顺序也会替换主图并记录变化。"""
        ProductImage.objects.create(
            product=self.product,
            image_asset=self.second_image,
            sort_order=1,
        )

        response = self.client.put(
            f"/api/products/{self.product.pk}/images/",
            {"image_ids": [self.second_image.pk, self.first_image.pk]},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.data["primary_image"]["id"],
            self.second_image.pk,
        )
        self.assertEqual(
            [item["id"] for item in response.data["images"]],
            [self.second_image.pk, self.first_image.pk],
        )

    def test_empty_image_ids_clear_relations_but_keep_assets(self):
        """草稿可以清空图片关系，公共图片资源继续保留。"""
        response = self.client.put(
            f"/api/products/{self.product.pk}/images/",
            {"image_ids": []},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(self.product.image_relations.exists())
        self.assertIsNone(response.data["primary_image"])
        self.assertEqual(response.data["images"], [])
        self.assertTrue(
            ImageAsset.objects.filter(pk=self.first_image.pk).exists()
        )

    def test_image_assets_are_protected_until_relation_is_removed(self):
        """图片仍被商品引用时不能删除，解除关系后可以删除资源。"""
        with self.assertRaises(ImageAssetManageError) as context:
            delete_image_asset(
                image_asset_id=self.first_image.pk,
                operator=self.root_user,
            )
        self.assertEqual(context.exception.code, "asset_in_use")

        response = self.client.put(
            f"/api/products/{self.product.pk}/images/",
            {"image_ids": []},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        delete_image_asset(
            image_asset_id=self.first_image.pk,
            operator=self.root_user,
        )
        self.assertFalse(
            ImageAsset.objects.filter(pk=self.first_image.pk).exists()
        )

    def test_replace_rejects_duplicate_missing_and_unknown_fields(self):
        """重复、不存在、缺失参数和额外字段都返回明确错误。"""
        cases = [
            (
                {"image_ids": [self.first_image.pk, self.first_image.pk]},
                "image_ids",
            ),
            ({"image_ids": [999999]}, "image_ids"),
            ({}, "image_ids"),
            (
                {"image_ids": [self.first_image.pk], "status": "active"},
                "status",
            ),
        ]

        for payload, expected_field in cases:
            with self.subTest(payload=payload):
                response = self.client.put(
                    f"/api/products/{self.product.pk}/images/",
                    payload,
                    format="json",
                )
                self.assertEqual(
                    response.status_code,
                    status.HTTP_400_BAD_REQUEST,
                )
                self.assertIn(expected_field, response.data)

        self.assertEqual(self.product.image_relations.count(), 1)

    def test_unchanged_image_order_returns_business_error(self):
        """图片编号和顺序没有变化时不更新商品或写成功日志。"""
        response = self.client.put(
            f"/api/products/{self.product.pk}/images/",
            {"image_ids": [self.first_image.pk]},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            response.data["code"],
            "product_images_not_changed",
        )
        self.assertFalse(OperationLog.objects.exists())

    def test_non_draft_image_update_is_rejected_and_audited(self):
        """非草稿商品图片在状态阶段完成前保持保护。"""
        self.product.status = Product.Status.ACTIVE
        self.product.save(update_fields=["status", "updated_at"])

        response = self.client.put(
            f"/api/products/{self.product.pk}/images/",
            {"image_ids": [self.second_image.pk]},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["code"], "product_not_draft")
        self.assertEqual(
            self.product.image_relations.get().image_asset,
            self.first_image,
        )
        log = OperationLog.objects.get(
            action="product_images.update",
            result=OperationLog.Result.FAILED,
        )
        self.assertEqual(log.failure_code, "product_not_draft")

    def test_image_update_without_permission_returns_403_and_log(self):
        """商品修改权限拒绝包含商品目标编号。"""
        ordinary_user = _create_user("NoProductImage")
        self.client.force_authenticate(ordinary_user)

        response = self.client.put(
            f"/api/products/{self.product.pk}/images/",
            {"image_ids": [self.second_image.pk]},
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

    def test_missing_product_returns_404(self):
        """不存在的商品不能建立图片关系。"""
        response = self.client.put(
            "/api/products/999999/images/",
            {"image_ids": [self.first_image.pk]},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class ProductImageServiceTests(TestCase):
    """商品图片服务保证关系、修改人和日志同事务提交。"""

    def setUp(self):
        self.operator = _create_user("ImageServiceRoot", is_root=True)
        self.product = Product.objects.create(
            sku="SKU-IMAGE-ROLLBACK",
            status=Product.Status.DRAFT,
            updated_by=None,
        )
        self.old_image = _create_image_asset("old.jpg", self.operator)
        self.new_image = _create_image_asset("new.jpg", self.operator)
        ProductImage.objects.create(
            product=self.product,
            image_asset=self.old_image,
            sort_order=0,
        )

    @patch(
        "apps.products.services.product_image_service.create_operation_log",
        side_effect=RuntimeError("audit failed"),
    )
    def test_audit_failure_rolls_back_image_relations(self, _mock_log):
        """日志失败时原图片和主图顺序完整恢复。"""
        with self.assertRaisesMessage(RuntimeError, "audit failed"):
            replace_product_images(
                product_id=self.product.pk,
                image_ids=[self.new_image.pk],
                operator=self.operator,
            )

        relation = self.product.image_relations.get()
        self.assertEqual(relation.image_asset, self.old_image)
        self.assertEqual(relation.sort_order, 0)
        self.product.refresh_from_db()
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
    """创建商品图片接口测试用户。"""
    user = User(
        username=username,
        nickname=username,
        status=User.Status.ACTIVE,
        is_root=is_root,
    )
    user.set_password("SecurePassword123!")
    user.save()
    return user
