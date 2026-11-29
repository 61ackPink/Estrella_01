"""
-*- coding: utf-8 -*-
@File  : test_10_product_delete_api.py
@Author: 61ackPink
@Time  : 2026/11/21
@Desc  : 商品删除、级联清理和业务关联保护测试
"""

import json
from decimal import Decimal
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db.models.deletion import ProtectedError
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.assets.models import ImageAsset
from apps.audit.models import OperationLog
from apps.audit.services import build_operation_log_presentation
from apps.inventory.models import InventoryProductMapping
from apps.overseas_warehouse.models import InventoryConnection, InventoryProvider, InventorySite
from apps.products.models import (
    Product,
    ProductCategory,
    ProductCategoryRelation,
    ProductImage,
    ProductAttachment,
    ProductSensitiveInfo,
    ProductTag,
    ProductTagRelation,
)
from apps.products.services import (
    create_product_file_attachment,
    delete_product,
)
from apps.users.models import User
from common.storage import PendingStorageDeletion, get_private_media_storage


class ProductDeleteAPITests(TestCase):
    """商品删除清理自有关系但保留公共业务对象。"""

    def setUp(self):
        self.client = APIClient()
        self.root_user = _create_user("ProductDeleteRoot", is_root=True)
        self.client.force_authenticate(self.root_user)
        self.category = ProductCategory.objects.create(name="删除测试分类")
        self.tag = ProductTag.objects.create(name="删除测试标签")
        self.image = _create_image_asset("delete.jpg", self.root_user)
        self.product = self._create_product_with_relations(
            sku="SKU-DELETE",
            status_value=Product.Status.DRAFT,
        )

    def test_delete_cascades_owned_data_and_keeps_shared_objects(self):
        """删除商品级联关系和敏感资料，不删除分类标签或图片资源。"""
        product_id = self.product.pk
        response = self.client.delete(f"/api/products/{product_id}/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["deleted_product_id"], product_id)
        self.assertFalse(Product.objects.filter(pk=product_id).exists())
        self.assertFalse(
            ProductCategoryRelation.objects.filter(
                product_id=product_id,
            ).exists()
        )
        self.assertFalse(
            ProductTagRelation.objects.filter(product_id=product_id).exists()
        )
        self.assertFalse(
            ProductImage.objects.filter(product_id=product_id).exists()
        )
        self.assertFalse(
            ProductSensitiveInfo.objects.filter(
                product_id=product_id,
            ).exists()
        )
        self.assertTrue(
            ProductCategory.objects.filter(pk=self.category.pk).exists()
        )
        self.assertTrue(ProductTag.objects.filter(pk=self.tag.pk).exists())
        self.assertTrue(ImageAsset.objects.filter(pk=self.image.pk).exists())

    def test_delete_product_preserves_archived_inventory_mapping(self):
        product_id = self.product.pk
        provider = InventoryProvider.objects.create(code="yuancang", name="元仓")
        site = InventorySite.objects.create(provider=provider, code="th", name="泰国站", country_code="TH")
        connection = InventoryConnection.objects.create(
            provider=provider, code="main", name="主账号", adapter="yuancang", credential_profile="default",
        )
        mapping = InventoryProductMapping.objects.create(
            site=site, connection=connection, historical_product_id=product_id,
            external_sku="SKU-OLD", external_sku_key="old-sku-key", account_fingerprint="archived-account",
        )

        response = self.client.delete(f"/api/products/{product_id}/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(Product.objects.filter(pk=product_id).exists())
        mapping.refresh_from_db()
        self.assertEqual(mapping.historical_product_id, product_id)
        self.assertEqual((mapping.site_id, mapping.connection_id, mapping.external_sku), (site.pk, connection.pk, "SKU-OLD"))

    def test_delete_log_keeps_non_sensitive_snapshot_only(self):
        """删除日志保存识别信息和关系数量，不保存敏感资料值。"""
        product_id = self.product.pk
        response = self.client.delete(f"/api/products/{product_id}/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        log = OperationLog.objects.get(action="products.delete")
        self.assertEqual(log.target_id, str(product_id))
        self.assertEqual(log.target_name, "SKU-DELETE")
        snapshot = log.changes["product"]["before"]
        self.assertEqual(snapshot["status"], Product.Status.DRAFT)
        self.assertEqual(snapshot["category_count"], 1)
        self.assertEqual(snapshot["tag_count"], 1)
        self.assertEqual(snapshot["image_count"], 1)
        self.assertTrue(snapshot["has_sensitive_info"])
        self.assertEqual(log.summary, "删除了商品【SKU-DELETE】")
        presentation = build_operation_log_presentation(log)
        self.assertEqual(presentation["changes"][0]["label"], "商品")
        serialized_log = json.dumps(log.changes, ensure_ascii=False)
        for secret in {
            "88.0000",
            "CNY",
            "https://secret.example.com/delete",
            "13900000000",
            "删除前敏感备注",
        }:
            self.assertNotIn(secret, serialized_log)

    def test_all_product_statuses_can_be_deleted(self):
        """草稿、正常和停用商品使用同一删除规则。"""
        Product.objects.filter(pk=self.product.pk).delete()

        for product_status in Product.Status.values:
            product = Product.objects.create(
                sku=f"SKU-DELETE-{product_status}",
                status=product_status,
            )
            response = self.client.delete(f"/api/products/{product.pk}/")

            with self.subTest(product_status=product_status):
                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.assertFalse(
                    Product.objects.filter(pk=product.pk).exists()
                )

    @patch(
        "apps.products.services.product_delete_service.Product.delete",
        side_effect=ProtectedError("protected", [object()]),
    )
    def test_protected_business_relation_rejects_delete_and_audits(
        self,
        _mock_delete,
    ):
        """未来出现受保护业务关联时返回稳定错误并建议停用。"""
        response = self.client.delete(
            f"/api/products/{self.product.pk}/",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            response.data["code"],
            "product_has_business_relations",
        )
        self.assertTrue(
            Product.objects.filter(pk=self.product.pk).exists()
        )
        log = OperationLog.objects.get(
            action="products.delete",
            result=OperationLog.Result.FAILED,
        )
        self.assertEqual(
            log.failure_code,
            "product_has_business_relations",
        )
        self.assertEqual(
            log.changes["attempted_status"],
            Product.Status.DRAFT,
        )

    def test_delete_without_permission_returns_403_and_audit_log(self):
        """商品删除权限拒绝记录商品目标和独立权限编码。"""
        ordinary_user = _create_user("NoProductDelete")
        self.client.force_authenticate(ordinary_user)

        response = self.client.delete(
            f"/api/products/{self.product.pk}/",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(
            Product.objects.filter(pk=self.product.pk).exists()
        )
        log = OperationLog.objects.get(
            action="products.delete",
            result=OperationLog.Result.FAILED,
        )
        self.assertEqual(log.target_type, "product")
        self.assertEqual(log.target_id, str(self.product.pk))
        self.assertEqual(log.failure_code, "rbac_permission_denied")

    def test_missing_product_returns_404(self):
        """不存在的商品不能删除。"""
        response = self.client.delete("/api/products/999999/")

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def _create_product_with_relations(self, *, sku, status_value):
        """创建包含全部当前自有关系的商品。"""
        product = Product.objects.create(
            sku=sku,
            name_zh="待删除商品",
            status=status_value,
            created_by=self.root_user,
            updated_by=self.root_user,
        )
        ProductCategoryRelation.objects.create(
            product=product,
            category=self.category,
            sort_order=0,
        )
        ProductTagRelation.objects.create(
            product=product,
            tag=self.tag,
        )
        ProductImage.objects.create(
            product=product,
            image_asset=self.image,
            sort_order=0,
        )
        ProductSensitiveInfo.objects.create(
            product=product,
            purchase_cost=Decimal("88.0000"),
            purchase_currency="CNY",
            purchase_url="https://secret.example.com/delete",
            contact_phone="13900000000",
            purchase_notes="删除前敏感备注",
        )
        return product


class ProductDeleteServiceTests(TestCase):
    """商品删除和成功日志保持同事务提交。"""

    def setUp(self):
        self.operator = _create_user("DeleteServiceRoot", is_root=True)
        self.client = APIClient()
        self.client.force_authenticate(self.operator)
        self.product = Product.objects.create(
            sku="SKU-DELETE-ROLLBACK",
            status=Product.Status.DISABLED,
        )

    def _create_file_attachment(self):
        """创建一个由私有存储管理的实际文件附件。"""
        return create_product_file_attachment(
            product_id=self.product.pk,
            uploaded_file=SimpleUploadedFile(
                "delete-product-manual.pdf",
                b"%PDF-1.7\ncontent",
                content_type="application/pdf",
            ),
            attachment_type=ProductAttachment.AttachmentType.MANUAL,
            name="随商品删除的说明书",
            operator=self.operator,
        )

    def test_delete_product_cleans_attachment_object_after_commit(self):
        """商品删除提交后清理文件附件，外链只删除记录。"""
        attachment = self._create_file_attachment()
        object_name = attachment.object_name
        ProductAttachment.objects.create(
            product=self.product,
            source_type=ProductAttachment.SourceType.EXTERNAL_URL,
            name="随商品删除的外链",
            external_url="https://example.com/delete-product.pdf",
        )
        storage = get_private_media_storage()

        with self.captureOnCommitCallbacks(execute=True):
            snapshot = delete_product(
                product_id=self.product.pk,
                operator=self.operator,
            )

        self.assertEqual(snapshot["attachment_count"], 2)
        self.assertEqual(snapshot["file_attachment_count"], 1)
        self.assertFalse(Product.objects.filter(pk=self.product.pk).exists())
        self.assertFalse(
            ProductAttachment.objects.filter(
                product_id=self.product.pk,
            ).exists()
        )
        self.assertFalse(storage.exists(object_name))
        delete_log = OperationLog.objects.get(action="products.delete")
        self.assertNotIn(object_name, str(delete_log.changes))

    def test_attachment_cleanup_failure_registers_retry(self):
        """商品已经删除时，附件文件清理失败登记重试任务。"""
        attachment = self._create_file_attachment()
        object_name = attachment.object_name
        storage = get_private_media_storage()

        with patch.object(
            storage,
            "delete",
            side_effect=OSError("private provider secret"),
        ):
            with self.assertLogs(
                "common.storage.services",
                level="ERROR",
            ):
                with self.captureOnCommitCallbacks(execute=True):
                    delete_product(
                        product_id=self.product.pk,
                        operator=self.operator,
                    )

        self.assertFalse(Product.objects.filter(pk=self.product.pk).exists())
        pending_deletion = PendingStorageDeletion.objects.get()
        self.assertEqual(pending_deletion.storage_alias, "private_media")
        self.assertEqual(pending_deletion.object_name, object_name)
        self.assertNotIn("secret", pending_deletion.last_error)

    def test_invalid_attachment_object_keeps_product(self):
        """附件位置异常时安全拒绝删除并写入脱敏失败日志。"""
        attachment = self._create_file_attachment()
        ProductAttachment.objects.filter(pk=attachment.pk).update(
            object_name="products/attachments/../secret.pdf",
        )

        response = self.client.delete(f"/api/products/{self.product.pk}/")

        self.assertEqual(
            response.data["code"],
            "product_attachment_object_name_invalid",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(Product.objects.filter(pk=self.product.pk).exists())
        self.assertTrue(
            ProductAttachment.objects.filter(pk=attachment.pk).exists()
        )
        failure_log = OperationLog.objects.get(
            action="products.delete",
            result=OperationLog.Result.FAILED,
        )
        self.assertEqual(
            failure_log.failure_code,
            "product_attachment_object_name_invalid",
        )
        self.assertEqual(
            failure_log.changes,
            {"attempted_status": Product.Status.DISABLED},
        )
        self.assertNotIn("secret.pdf", str(failure_log.changes))

    @patch(
        "apps.products.services.product_delete_service.create_operation_log",
        side_effect=RuntimeError("audit failed"),
    )
    def test_audit_failure_rolls_back_product_delete(self, _mock_log):
        """日志失败时回滚删除并向接口返回安全错误。"""
        attachment = self._create_file_attachment()
        storage = get_private_media_storage()
        OperationLog.objects.all().delete()
        internal_secret = "audit failed"

        with self.captureOnCommitCallbacks(execute=True) as callbacks:
            response = self.client.delete(
                f"/api/products/{self.product.pk}/"
            )

        self.assertEqual(callbacks, [])
        self.assertEqual(
            response.status_code,
            status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
        self.assertEqual(response.data["code"], "product_delete_failed")
        self.assertNotIn(internal_secret, str(response.data))
        self.assertTrue(
            Product.objects.filter(sku="SKU-DELETE-ROLLBACK").exists()
        )
        self.assertTrue(
            ProductAttachment.objects.filter(pk=attachment.pk).exists()
        )
        self.assertTrue(storage.exists(attachment.object_name))
        failure_log = OperationLog.objects.get(
            action="products.delete",
            result=OperationLog.Result.FAILED,
        )
        self.assertEqual(failure_log.failure_code, "product_delete_failed")
        self.assertEqual(
            failure_log.changes,
            {"attempted_status": Product.Status.DISABLED},
        )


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
    """创建商品删除接口测试用户。"""
    user = User(
        username=username,
        nickname=username,
        status=User.Status.ACTIVE,
        is_root=is_root,
    )
    user.set_password("SecurePassword123!")
    user.save()
    return user
