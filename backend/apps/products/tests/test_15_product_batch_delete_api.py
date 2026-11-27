"""
-*- coding: utf-8 -*-
@File  : test_15_product_batch_delete_api.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品批量安全删除、部分成功、级联清理和批次日志测试
"""

from decimal import Decimal
from unittest.mock import patch
from uuid import UUID, uuid4

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db.models.deletion import ProtectedError
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.assets.models import ImageAsset
from apps.audit.models import OperationLog
from apps.audit.services import create_operation_log
from apps.products.models import (
    Product,
    ProductAttachment,
    ProductCategory,
    ProductCategoryRelation,
    ProductImage,
    ProductSensitiveInfo,
    ProductTag,
    ProductTagRelation,
)
from apps.products.services import create_product_file_attachment
from apps.users.models import User
from common.storage import get_private_media_storage


class ProductBatchDeleteAPITests(TestCase):
    """批量删除接口逐项复用关联保护并共享批次编号。"""

    def setUp(self):
        self.client = APIClient()
        self.root_user = _create_user("BatchDeleteRoot", is_root=True)
        self.client.force_authenticate(self.root_user)
        self.category = ProductCategory.objects.create(name="批量删除分类")
        self.tag = ProductTag.objects.create(name="批量删除标签")
        self.image = _create_image_asset(
            "batch-delete.jpg",
            self.root_user,
        )

    def test_partial_success_cascades_owned_data_and_writes_batch_logs(self):
        """正常项删除，受保护、异常附件和不存在项各自失败。"""
        success_product = self._create_product_with_relations(
            "SKU-BATCH-DELETE-SUCCESS",
            Product.Status.ACTIVE,
        )
        protected_product = Product.objects.create(
            sku="SKU-BATCH-DELETE-PROTECTED",
            status=Product.Status.DISABLED,
        )
        success_attachment = self._create_file_attachment(success_product)
        protected_attachment = self._create_file_attachment(
            protected_product,
        )
        invalid_product = Product.objects.create(
            sku="SKU-BATCH-DELETE-INVALID-ATTACHMENT",
            status=Product.Status.DRAFT,
        )
        invalid_attachment = self._create_file_attachment(invalid_product)
        invalid_object_name = invalid_attachment.object_name
        ProductAttachment.objects.filter(pk=invalid_attachment.pk).update(
            object_name="products/attachments/../secret.pdf",
        )
        storage = get_private_media_storage()
        missing_id = 999999
        original_delete = Product.delete

        def delete_side_effect(instance, *args, **kwargs):
            if instance.pk == protected_product.pk:
                raise ProtectedError("protected", [object()])
            return original_delete(instance, *args, **kwargs)

        with self.captureOnCommitCallbacks(execute=True):
            with patch(
                "apps.products.services.product_delete_service."
                "Product.delete",
                autospec=True,
                side_effect=delete_side_effect,
            ):
                response = self.client.post(
                    "/api/products/batch/delete/",
                    {
                        "product_ids": [
                            success_product.pk,
                            protected_product.pk,
                            invalid_product.pk,
                            missing_id,
                        ]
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
                success_product.pk,
                protected_product.pk,
                invalid_product.pk,
                missing_id,
            ],
        )
        self.assertEqual(
            [item["code"] for item in response.data["results"]],
            [
                "",
                "product_has_business_relations",
                "product_attachment_object_name_invalid",
                "product_not_found",
            ],
        )
        self.assertFalse(
            Product.objects.filter(pk=success_product.pk).exists()
        )
        self.assertTrue(
            Product.objects.filter(pk=protected_product.pk).exists()
        )
        self.assertTrue(
            Product.objects.filter(pk=invalid_product.pk).exists()
        )
        self.assertFalse(storage.exists(success_attachment.object_name))
        self.assertTrue(storage.exists(protected_attachment.object_name))
        self.assertTrue(storage.exists(invalid_object_name))
        self.assertTrue(
            ProductAttachment.objects.filter(
                pk=protected_attachment.pk,
            ).exists()
        )
        self.assertTrue(
            ProductAttachment.objects.filter(
                pk=invalid_attachment.pk,
            ).exists()
        )
        self.assertFalse(
            ProductCategoryRelation.objects.filter(
                product_id=success_product.pk,
            ).exists()
        )
        self.assertFalse(
            ProductTagRelation.objects.filter(
                product_id=success_product.pk,
            ).exists()
        )
        self.assertFalse(
            ProductImage.objects.filter(
                product_id=success_product.pk,
            ).exists()
        )
        self.assertFalse(
            ProductSensitiveInfo.objects.filter(
                product_id=success_product.pk,
            ).exists()
        )
        self.assertTrue(
            ProductCategory.objects.filter(pk=self.category.pk).exists()
        )
        self.assertTrue(ProductTag.objects.filter(pk=self.tag.pk).exists())
        self.assertTrue(ImageAsset.objects.filter(pk=self.image.pk).exists())

        batch_id = UUID(response.data["batch_id"])
        logs = OperationLog.objects.filter(action="products.delete")
        self.assertEqual(logs.count(), 4)
        self.assertSetEqual(
            set(logs.values_list("batch_id", flat=True)),
            {batch_id},
        )
        self.assertEqual(
            logs.get(target_id=str(protected_product.pk)).failure_code,
            "product_has_business_relations",
        )
        invalid_log = logs.get(target_id=str(invalid_product.pk))
        self.assertEqual(
            invalid_log.failure_code,
            "product_attachment_object_name_invalid",
        )
        self.assertNotIn("secret.pdf", str(invalid_log.changes))
        self.assertEqual(
            logs.get(target_id=str(missing_id)).failure_code,
            "product_not_found",
        )

    def test_all_product_statuses_can_be_deleted_in_one_batch(self):
        """草稿、正常和停用商品继续使用相同删除规则。"""
        products = [
            Product.objects.create(
                sku=f"SKU-BATCH-DELETE-{product_status}",
                status=product_status,
            )
            for product_status in Product.Status.values
        ]

        response = self.client.post(
            "/api/products/batch/delete/",
            {"product_ids": [product.pk for product in products]},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["success_count"], 3)
        self.assertFalse(
            Product.objects.filter(
                pk__in=[product.pk for product in products],
            ).exists()
        )

    def test_all_business_failures_still_return_processed_result(self):
        """合法请求即使全部失败也返回逐项业务结果。"""
        protected_product = Product.objects.create(
            sku="SKU-BATCH-DELETE-ALL-FAILED",
        )
        original_delete = Product.delete

        def delete_side_effect(instance, *args, **kwargs):
            if instance.pk == protected_product.pk:
                raise ProtectedError("protected", [object()])
            return original_delete(instance, *args, **kwargs)

        with patch(
            "apps.products.services.product_delete_service.Product.delete",
            autospec=True,
            side_effect=delete_side_effect,
        ):
            response = self.client.post(
                "/api/products/batch/delete/",
                {"product_ids": [protected_product.pk, 999999]},
                format="json",
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["success_count"], 0)
        self.assertEqual(response.data["failed_count"], 2)
        self.assertEqual(
            [item["result"] for item in response.data["results"]],
            [OperationLog.Result.FAILED, OperationLog.Result.FAILED],
        )

    def test_client_batch_id_is_reused_and_missing_id_is_generated(self):
        """合法请求头批次编号复用，缺失时由后端生成 UUID v4。"""
        first_product = Product.objects.create(sku="SKU-BATCH-DELETE-HEADER")
        second_product = Product.objects.create(
            sku="SKU-BATCH-DELETE-GENERATED",
        )
        batch_id = uuid4()

        client_response = self.client.post(
            "/api/products/batch/delete/",
            {"product_ids": [first_product.pk]},
            format="json",
            HTTP_X_BATCH_ID=str(batch_id),
        )
        generated_response = self.client.post(
            "/api/products/batch/delete/",
            {"product_ids": [second_product.pk]},
            format="json",
        )

        self.assertEqual(UUID(client_response.data["batch_id"]), batch_id)
        generated_id = UUID(generated_response.data["batch_id"])
        self.assertEqual(generated_id.version, 4)
        self.assertNotEqual(generated_id, batch_id)

    def test_request_level_validation_returns_400_without_logs(self):
        """空数组、重复编号、数量超限和额外字段属于请求错误。"""
        cases = [
            {"product_ids": []},
            {"product_ids": [1, 1]},
            {"product_ids": list(range(1, 102))},
            {"product_ids": [0]},
            {"product_ids": [1], "force": True},
        ]

        for payload in cases:
            with self.subTest(payload=payload):
                response = self.client.post(
                    "/api/products/batch/delete/",
                    payload,
                    format="json",
                )
                self.assertEqual(
                    response.status_code,
                    status.HTTP_400_BAD_REQUEST,
                )

        self.assertFalse(OperationLog.objects.exists())

    def test_permission_denial_keeps_client_batch_id(self):
        """权限拒绝按 products.delete 写入批次失败日志。"""
        ordinary_user = _create_user("NoBatchDeletePermission")
        self.client.force_authenticate(ordinary_user)
        batch_id = uuid4()

        response = self.client.post(
            "/api/products/batch/delete/",
            {"product_ids": [1]},
            format="json",
            HTTP_X_BATCH_ID=str(batch_id),
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        log = OperationLog.objects.get(
            action="products.delete",
            result=OperationLog.Result.FAILED,
        )
        self.assertEqual(log.batch_id, batch_id)
        self.assertEqual(log.failure_code, "rbac_permission_denied")
        self.assertEqual(log.target_type, "product")
        self.assertEqual(log.target_id, "")

    def test_unexpected_audit_failure_rolls_back_whole_batch(self):
        """系统异常回滚整批，并返回安全错误和脱敏失败日志。"""
        first_product = Product.objects.create(
            sku="SKU-BATCH-DELETE-ROLLBACK-1",
        )
        second_product = Product.objects.create(
            sku="SKU-BATCH-DELETE-ROLLBACK-2",
        )
        first_attachment = self._create_file_attachment(first_product)
        second_attachment = self._create_file_attachment(second_product)
        storage = get_private_media_storage()
        OperationLog.objects.all().delete()
        log_call_count = 0

        def fail_second_delete_log(*args, **kwargs):
            nonlocal log_call_count
            log_call_count += 1
            if log_call_count == 2:
                raise RuntimeError("audit failed")
            return create_operation_log(*args, **kwargs)

        with patch(
            "apps.products.services.product_delete_service."
            "create_operation_log",
            side_effect=fail_second_delete_log,
        ):
            with self.captureOnCommitCallbacks(execute=True) as callbacks:
                response = self.client.post(
                    "/api/products/batch/delete/",
                    {
                        "product_ids": [
                            first_product.pk,
                            second_product.pk,
                        ]
                    },
                    format="json",
                )

        self.assertEqual(callbacks, [])
        self.assertEqual(
            response.status_code,
            status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
        self.assertEqual(
            response.data["code"],
            "product_batch_delete_failed",
        )
        self.assertNotIn("audit failed", str(response.data))
        self.assertTrue(Product.objects.filter(pk=first_product.pk).exists())
        self.assertTrue(Product.objects.filter(pk=second_product.pk).exists())
        self.assertTrue(
            ProductAttachment.objects.filter(pk=first_attachment.pk).exists()
        )
        self.assertTrue(
            ProductAttachment.objects.filter(pk=second_attachment.pk).exists()
        )
        self.assertTrue(storage.exists(first_attachment.object_name))
        self.assertTrue(storage.exists(second_attachment.object_name))
        failure_log = OperationLog.objects.get(
            action="products.delete",
            result=OperationLog.Result.FAILED,
        )
        self.assertEqual(
            failure_log.failure_code,
            "product_batch_delete_failed",
        )
        self.assertEqual(failure_log.changes, {"requested_count": 2})
        self.assertEqual(failure_log.target_id, "")

    def _create_file_attachment(self, product):
        """创建用于验证批量删除事务边界的实际文件附件。"""
        return create_product_file_attachment(
            product_id=product.pk,
            uploaded_file=SimpleUploadedFile(
                f"{product.sku}.pdf",
                b"%PDF-1.7\ncontent",
                content_type="application/pdf",
            ),
            attachment_type=ProductAttachment.AttachmentType.MANUAL,
            name=f"{product.sku} 说明书",
            operator=self.root_user,
        )

    def _create_product_with_relations(self, sku, product_status):
        """创建包含当前全部自有关系的商品。"""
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
        ProductTagRelation.objects.create(product=product, tag=self.tag)
        ProductImage.objects.create(
            product=product,
            image_asset=self.image,
            sort_order=0,
        )
        ProductSensitiveInfo.objects.create(
            product=product,
            purchase_cost=Decimal("18.0000"),
            purchase_currency="CNY",
            purchase_notes="批量删除前敏感备注",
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
    """创建商品批量删除接口测试用户。"""
    user = User(
        username=username,
        nickname=username,
        status=User.Status.ACTIVE,
        is_root=is_root,
    )
    user.set_password("SecurePassword123!")
    user.save()
    return user
