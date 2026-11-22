"""
-*- coding: utf-8 -*-
@File  : test_23_product_attachment_api.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品附件创建、查询、访问、修改、删除和权限接口测试
"""

import json
from unittest.mock import MagicMock, patch

from django.core.exceptions import ImproperlyConfigured
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from apps.audit.models import OperationLog
from apps.products.models import Product, ProductAttachment
from apps.products.services import (
    ProductAttachmentAccessResult,
    ProductAttachmentAccessType,
)
from apps.rbac.models import Permission, Role
from apps.users.models import User
from common.storage import PrivateStorageAccess, get_private_media_storage


class ProductAttachmentAPITests(TestCase):
    """附件 API 只暴露安全元数据并正确执行独立权限。"""

    def setUp(self):
        self.client = APIClient()
        self.root_user = _create_user("AttachmentAPIRoot", is_root=True)
        self.client.force_authenticate(self.root_user)
        self.product = Product.objects.create(sku="SKU-ATTACHMENT-API")
        self.list_url = f"/api/products/{self.product.pk}/attachments/"

    def test_create_file_attachment_returns_safe_metadata(self):
        """文件上传返回元数据但不泄露私有对象键或访问地址。"""
        response = self.client.post(
            self.list_url,
            {
                "source_type": ProductAttachment.SourceType.FILE,
                "attachment_type": (
                    ProductAttachment.AttachmentType.MANUAL
                ),
                "name": "产品说明书",
                "notes": "中文版",
                "file": SimpleUploadedFile(
                    "manual.pdf",
                    b"%PDF-1.7\ncontent",
                    content_type="application/pdf",
                ),
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["source_type"], "file")
        self.assertEqual(response.data["original_filename"], "manual.pdf")
        self.assertEqual(response.data["created_by_id"], self.root_user.pk)
        _assert_private_location_hidden(self, response.data)

    def test_create_external_attachment_returns_no_external_url(self):
        """外链可以创建，但完整地址不进入普通创建响应。"""
        response = self.client.post(
            self.list_url,
            {
                "source_type": ProductAttachment.SourceType.EXTERNAL_URL,
                "attachment_type": (
                    ProductAttachment.AttachmentType.DESIGN_SOURCE
                ),
                "name": "设计源文件",
                "external_url": "https://example.com/design.ai",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["source_type"], "external_url")
        self.assertEqual(response.data["original_filename"], "")
        self.assertIsNone(response.data["file_size"])
        _assert_private_location_hidden(self, response.data)

    def test_list_and_detail_are_scoped_to_product_and_hide_locations(self):
        """列表详情按商品隔离，并且始终不返回内部或外部地址。"""
        attachment = ProductAttachment.objects.create(
            product=self.product,
            source_type=ProductAttachment.SourceType.EXTERNAL_URL,
            attachment_type=ProductAttachment.AttachmentType.MANUAL,
            name="外部说明书",
            external_url="https://secret.example.com/manual.pdf",
        )
        other_product = Product.objects.create(sku="SKU-OTHER")

        list_response = self.client.get(self.list_url)
        detail_response = self.client.get(
            f"{self.list_url}{attachment.pk}/",
        )
        mismatched_response = self.client.get(
            f"/api/products/{other_product.pk}/attachments/"
            f"{attachment.pk}/",
        )

        self.assertEqual(list_response.status_code, status.HTTP_200_OK)
        self.assertEqual(list_response.data["count"], 1)
        self.assertEqual(
            list_response.data["results"][0]["id"],
            attachment.pk,
        )
        _assert_private_location_hidden(
            self,
            list_response.data["results"][0],
        )
        self.assertEqual(detail_response.status_code, status.HTTP_200_OK)
        self.assertIsNone(detail_response.data["created_by_id"])
        self.assertIsNone(detail_response.data["created_by_username"])
        _assert_private_location_hidden(self, detail_response.data)
        self.assertEqual(
            mismatched_response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_update_changes_only_display_info_and_returns_safe_metadata(self):
        """修改接口只更新展示字段并保持来源和地址不可变。"""
        attachment = ProductAttachment.objects.create(
            product=self.product,
            source_type=ProductAttachment.SourceType.EXTERNAL_URL,
            attachment_type=ProductAttachment.AttachmentType.MANUAL,
            name="外部说明书",
            notes="旧备注",
            external_url="https://example.com/manual.pdf",
        )
        detail_url = f"{self.list_url}{attachment.pk}/"

        response = self.client.patch(
            detail_url,
            {
                "attachment_type": "test_report",
                "name": " 检测报告 ",
                "notes": "内部新备注",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["name"], "检测报告")
        self.assertEqual(response.data["attachment_type"], "test_report")
        self.assertEqual(response.data["notes"], "内部新备注")
        _assert_private_location_hidden(self, response.data)
        attachment.refresh_from_db()
        self.assertEqual(attachment.source_type, "external_url")
        self.assertEqual(
            attachment.external_url,
            "https://example.com/manual.pdf",
        )
        update_log = OperationLog.objects.get(
            action="product_attachments.update",
        )
        self.assertTrue(update_log.changes["notes_changed"])
        self.assertNotIn("内部新备注", str(update_log.changes))
        self.assertNotIn(attachment.external_url, str(update_log.changes))

        immutable_response = self.client.patch(
            detail_url,
            {"external_url": "https://example.com/changed.pdf"},
            format="json",
        )
        unchanged_response = self.client.patch(
            detail_url,
            {"name": "检测报告"},
            format="json",
        )
        other_product = Product.objects.create(sku="SKU-UPDATE-OTHER")
        mismatched_response = self.client.patch(
            f"/api/products/{other_product.pk}/attachments/"
            f"{attachment.pk}/",
            {"name": "跨商品修改"},
            format="json",
        )

        self.assertEqual(
            immutable_response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertIn("external_url", immutable_response.data)
        self.assertEqual(
            unchanged_response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            unchanged_response.data["code"],
            "product_attachment_not_changed",
        )
        self.assertEqual(
            mismatched_response.status_code,
            status.HTTP_404_NOT_FOUND,
        )
        failure_logs = OperationLog.objects.filter(
            action="product_attachments.update",
            result=OperationLog.Result.FAILED,
        ).order_by("id")
        self.assertEqual(failure_logs.count(), 3)
        self.assertEqual(
            [item.failure_code for item in failure_logs],
            [
                "product_attachment_validation_failed",
                "product_attachment_not_changed",
                "product_attachment_not_found",
            ],
        )
        self.assertTrue(failure_logs.first().changes["has_unsupported_fields"])
        serialized_failures = json.dumps(
            list(failure_logs.values("changes")),
            ensure_ascii=False,
        )
        self.assertNotIn("https://example.com/changed.pdf", serialized_failures)
        self.assertNotIn("跨商品修改", serialized_failures)
        self.assertNotIn("内部新备注", serialized_failures)

    def test_update_hides_audit_failure_and_rolls_back(self):
        """成功审计失败时修改回滚，并返回不含内部详情的稳定 500。"""
        attachment = ProductAttachment.objects.create(
            product=self.product,
            source_type=ProductAttachment.SourceType.EXTERNAL_URL,
            name="修改前名称",
            external_url="https://example.com/manual.pdf",
        )
        audit_secret = "secret-update-audit-backend"
        with patch(
            "apps.products.services.product_attachment_update_service."
            "create_operation_log",
            side_effect=RuntimeError(audit_secret),
        ):
            response = self.client.patch(
                f"{self.list_url}{attachment.pk}/",
                {"name": "修改后名称", "notes": "私密备注"},
                format="json",
            )

        self.assertEqual(
            response.status_code,
            status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
        self.assertEqual(
            response.data["code"],
            "product_attachment_update_failed",
        )
        self.assertNotIn(audit_secret, str(response.data))
        attachment.refresh_from_db()
        self.assertEqual(attachment.name, "修改前名称")
        self.assertEqual(attachment.notes, "")
        failure_log = OperationLog.objects.get(
            action="product_attachments.update",
            result=OperationLog.Result.FAILED,
        )
        self.assertEqual(
            failure_log.failure_code,
            "product_attachment_update_failed",
        )
        self.assertNotIn("修改后名称", str(failure_log.changes))
        self.assertNotIn("私密备注", str(failure_log.changes))

    def test_delete_file_attachment_returns_safe_id_and_cleans_object(self):
        """删除接口只返回编号，并在事务提交后清理私有对象。"""
        create_response = self.client.post(
            self.list_url,
            {
                "source_type": ProductAttachment.SourceType.FILE,
                "name": "待删除说明书",
                "notes": "不能进入删除响应",
                "file": SimpleUploadedFile(
                    "delete-manual.pdf",
                    b"%PDF-1.7\ncontent",
                    content_type="application/pdf",
                ),
            },
            format="multipart",
        )
        attachment = ProductAttachment.objects.get(
            pk=create_response.data["id"],
        )
        attachment_id = attachment.pk
        object_name = attachment.object_name
        storage = get_private_media_storage()

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.delete(
                f"{self.list_url}{attachment_id}/",
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.data,
            {"deleted_attachment_id": attachment_id},
        )
        self.assertNotIn("不能进入删除响应", str(response.data))
        self.assertNotIn(object_name, str(response.data))
        self.assertFalse(
            ProductAttachment.objects.filter(pk=attachment_id).exists()
        )
        self.assertFalse(storage.exists(object_name))
        delete_log = OperationLog.objects.get(
            action="product_attachments.delete",
        )
        self.assertEqual(delete_log.target_id, str(attachment_id))
        self.assertNotIn(object_name, str(delete_log.changes))

    def test_delete_scopes_product_and_requires_manage_permission(self):
        """删除按商品隔离，并且只有附件管理权限可以执行。"""
        attachment = ProductAttachment.objects.create(
            product=self.product,
            source_type=ProductAttachment.SourceType.EXTERNAL_URL,
            name="待删除外链",
            external_url="https://example.com/delete.pdf",
        )
        other_product = Product.objects.create(sku="SKU-DELETE-OTHER")
        mismatched_response = self.client.delete(
            f"/api/products/{other_product.pk}/attachments/"
            f"{attachment.pk}/",
        )

        view_permission = Permission.objects.create(
            name="查看删除测试附件",
            code="products.view_attachments",
        )
        manage_permission = Permission.objects.create(
            name="管理删除测试附件",
            code="products.manage_attachments",
        )
        viewer = _create_user_with_permission(
            "AttachmentDeleteViewer",
            "attachment_delete_viewer",
            view_permission,
        )
        manager = _create_user_with_permission(
            "AttachmentDeleteManager",
            "attachment_delete_manager",
            manage_permission,
        )

        detail_url = f"{self.list_url}{attachment.pk}/"
        self.client.force_authenticate(viewer)
        denied_response = self.client.delete(detail_url)
        self.client.force_authenticate(manager)
        allowed_response = self.client.delete(detail_url)

        self.assertEqual(
            mismatched_response.status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(
            mismatched_response.data["code"],
            "product_attachment_not_found",
        )
        self.assertEqual(
            denied_response.status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(allowed_response.status_code, status.HTTP_200_OK)
        denial_log = OperationLog.objects.get(
            action="products.manage_attachments",
            result=OperationLog.Result.FAILED,
        )
        self.assertEqual(denial_log.target_type, "product_attachment")
        self.assertEqual(denial_log.target_id, str(attachment.pk))
        failure_log = OperationLog.objects.get(
            action="product_attachments.delete",
            result=OperationLog.Result.FAILED,
        )
        self.assertEqual(
            failure_log.failure_code,
            "product_attachment_not_found",
        )
        self.assertEqual(
            failure_log.changes,
            {"product_id": other_product.pk},
        )
        self.assertNotIn(attachment.name, str(failure_log.changes))
        self.assertNotIn(attachment.external_url, str(failure_log.changes))

    def test_delete_hides_internal_failures_and_rolls_back(self):
        """审计及未预期异常返回稳定500，并保留附件记录。"""
        attachment = ProductAttachment.objects.create(
            product=self.product,
            source_type=ProductAttachment.SourceType.EXTERNAL_URL,
            name="删除异常附件",
            notes="删除异常私密备注",
            external_url="https://example.com/delete-secret.pdf",
        )
        detail_url = f"{self.list_url}{attachment.pk}/"
        audit_secret = "secret-delete-audit-backend"
        with patch(
            "apps.products.services.product_attachment_delete_service."
            "create_operation_log",
            side_effect=RuntimeError(audit_secret),
        ):
            audit_response = self.client.delete(detail_url)

        internal_secret = "secret-delete-internal-backend"
        with patch(
            "apps.products.api.views.product_attachment."
            "delete_product_attachment",
            side_effect=RuntimeError(internal_secret),
        ):
            internal_response = self.client.delete(detail_url)

        for response, secret in (
            (audit_response, audit_secret),
            (internal_response, internal_secret),
        ):
            with self.subTest(secret=secret):
                self.assertEqual(
                    response.status_code,
                    status.HTTP_500_INTERNAL_SERVER_ERROR,
                )
                self.assertEqual(
                    response.data["code"],
                    "product_attachment_delete_failed",
                )
                self.assertNotIn(secret, str(response.data))

        self.assertTrue(
            ProductAttachment.objects.filter(pk=attachment.pk).exists()
        )
        failure_logs = OperationLog.objects.filter(
            action="product_attachments.delete",
            result=OperationLog.Result.FAILED,
        ).order_by("id")
        self.assertEqual(failure_logs.count(), 2)
        self.assertEqual(
            [item.failure_code for item in failure_logs],
            [
                "product_attachment_delete_failed",
                "product_attachment_delete_failed",
            ],
        )
        serialized_failures = json.dumps(
            list(failure_logs.values("target_name", "changes")),
            ensure_ascii=False,
        )
        self.assertNotIn(attachment.name, serialized_failures)
        self.assertNotIn(attachment.notes, serialized_failures)
        self.assertNotIn(attachment.external_url, serialized_failures)

    def test_create_rejects_invalid_source_payload_and_unknown_fields(self):
        """参数与文件失败会被拒绝，并只记录安全的尝试元数据。"""
        cases = [
            (
                {
                    "source_type": "file",
                    "name": "缺少文件",
                },
                "file",
            ),
            (
                {
                    "source_type": "external_url",
                    "name": "缺少链接",
                },
                "external_url",
            ),
            (
                {
                    "source_type": "external_url",
                    "name": "FTP 链接",
                    "external_url": "ftp://example.com/file.pdf",
                },
                "external_url",
            ),
            (
                {
                    "source_type": "external_url",
                    "name": "额外字段",
                    "external_url": "https://example.com/file.pdf",
                    "object_name": "products/attachments/secret.pdf",
                },
                "object_name",
            ),
        ]

        for payload, expected_field in cases:
            with self.subTest(expected_field=expected_field):
                response = self.client.post(
                    self.list_url,
                    payload,
                    format="json",
                )
                self.assertEqual(
                    response.status_code,
                    status.HTTP_400_BAD_REQUEST,
                )
                self.assertIn(expected_field, response.data)

        invalid_file_response = self.client.post(
            self.list_url,
            {
                "source_type": "file",
                "name": "伪造 PDF",
                "file": SimpleUploadedFile("fake.pdf", b"not-pdf"),
            },
            format="multipart",
        )
        self.assertEqual(
            invalid_file_response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            invalid_file_response.data["code"],
            "product_attachment_file_content_invalid",
        )
        self.assertFalse(ProductAttachment.objects.exists())

        failure_logs = OperationLog.objects.filter(
            action="product_attachments.create",
            result=OperationLog.Result.FAILED,
        ).order_by("id")
        self.assertEqual(failure_logs.count(), 5)
        self.assertEqual(
            failure_logs.last().failure_code,
            "product_attachment_file_content_invalid",
        )
        self.assertEqual(
            set(failure_logs.last().changes),
            {
                "attempted_source_type",
                "attempted_attachment_type",
                "attempted_original_filename",
                "attempted_file_size",
                "has_external_url",
            },
        )
        serialized_logs = json.dumps(
            list(failure_logs.values("changes")),
            ensure_ascii=False,
        )
        self.assertNotIn("products/attachments/secret.pdf", serialized_logs)
        self.assertNotIn("https://example.com/file.pdf", serialized_logs)
        self.assertNotIn("伪造 PDF", serialized_logs)

    def test_create_hides_storage_and_internal_failure_details(self):
        """存储与内部异常安全返回并留下脱敏失败日志。"""
        storage_secret = "secret-private-storage-bucket"
        with patch(
            "apps.products.services.product_attachment_service."
            "get_private_media_storage",
            side_effect=ImproperlyConfigured(storage_secret),
        ):
            storage_response = self.client.post(
                self.list_url,
                {
                    "source_type": "file",
                    "name": "存储失败文件",
                    "file": SimpleUploadedFile(
                        "storage-failure.pdf",
                        b"%PDF-1.7\ncontent",
                        content_type="application/pdf",
                    ),
                },
                format="multipart",
            )

        self.assertEqual(
            storage_response.status_code,
            status.HTTP_503_SERVICE_UNAVAILABLE,
        )
        self.assertEqual(
            storage_response.data["code"],
            "product_attachment_storage_unavailable",
        )
        self.assertNotIn(storage_secret, str(storage_response.data))

        audit_secret = "secret-audit-backend"
        with patch(
            "apps.products.services.product_attachment_service."
            "create_operation_log",
            side_effect=RuntimeError(audit_secret),
        ):
            internal_response = self.client.post(
                self.list_url,
                {
                    "source_type": "external_url",
                    "name": "审计失败外链",
                    "external_url": "https://example.com/internal-failure",
                },
                format="json",
            )

        self.assertEqual(
            internal_response.status_code,
            status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
        self.assertEqual(
            internal_response.data["code"],
            "product_attachment_create_failed",
        )
        self.assertNotIn(audit_secret, str(internal_response.data))
        self.assertFalse(ProductAttachment.objects.exists())
        failure_logs = OperationLog.objects.filter(
            action="product_attachments.create",
            result=OperationLog.Result.FAILED,
        ).order_by("id")
        self.assertEqual(failure_logs.count(), 2)
        self.assertEqual(
            [item.failure_code for item in failure_logs],
            [
                "product_attachment_storage_unavailable",
                "product_attachment_create_failed",
            ],
        )
        serialized_failures = json.dumps(
            list(failure_logs.values("target_name", "changes")),
            ensure_ascii=False,
        )
        self.assertNotIn("审计失败外链", serialized_failures)
        self.assertNotIn(
            "https://example.com/internal-failure",
            serialized_failures,
        )

    def test_access_returns_external_signed_and_local_delivery(self):
        """独立访问接口按存储能力返回外链、签名地址或文件流。"""
        external_attachment = ProductAttachment.objects.create(
            product=self.product,
            source_type=ProductAttachment.SourceType.EXTERNAL_URL,
            name="外部说明书",
            external_url="https://example.com/manual.pdf",
        )
        external_response = self.client.post(
            f"{self.list_url}{external_attachment.pk}/access/",
            {},
            format="json",
        )

        create_response = self.client.post(
            self.list_url,
            {
                "source_type": "file",
                "name": "本地说明书",
                "file": SimpleUploadedFile(
                    "manual.pdf",
                    b"%PDF-1.7\nprotected-content",
                    content_type="application/pdf",
                ),
            },
            format="multipart",
        )
        file_attachment = ProductAttachment.objects.get(
            pk=create_response.data["id"],
        )
        access_url = f"{self.list_url}{file_attachment.pk}/access/"
        local_response = self.client.post(access_url, {}, format="json")
        local_content = b"".join(local_response.streaming_content)

        expires_at = timezone.now()
        with patch(
            "apps.products.services.product_attachment_access_service."
            "create_private_storage_access",
            return_value=PrivateStorageAccess(
                url="https://private.example/file?signature=short-lived",
                expires_at=expires_at,
            ),
        ):
            signed_response = self.client.post(
                access_url,
                {},
                format="json",
            )

        self.assertEqual(external_response.status_code, status.HTTP_200_OK)
        self.assertEqual(external_response.data["access_type"], "external_url")
        self.assertEqual(
            external_response.data["url"],
            "https://example.com/manual.pdf",
        )
        self.assertIsNone(external_response.data["expires_at"])
        self.assertEqual(local_response.status_code, status.HTTP_200_OK)
        self.assertEqual(local_response["Content-Type"], "application/pdf")
        self.assertIn("manual.pdf", local_response["Content-Disposition"])
        self.assertEqual(local_content, b"%PDF-1.7\nprotected-content")
        self.assertEqual(signed_response.status_code, status.HTTP_200_OK)
        self.assertEqual(signed_response.data["access_type"], "signed_url")
        self.assertEqual(signed_response.data["expires_at"], expires_at)

        access_logs = OperationLog.objects.filter(
            action="product_attachments.access",
            result=OperationLog.Result.SUCCESS,
        ).order_by("id")
        self.assertEqual(access_logs.count(), 3)
        self.assertEqual(
            [item.changes["access_type"] for item in access_logs],
            ["external_url", "local_file", "signed_url"],
        )
        self.assertEqual(
            set(access_logs.first().changes),
            {
                "product_id",
                "source_type",
                "attachment_type",
                "access_type",
            },
        )
        serialized_logs = json.dumps(
            list(access_logs.values("target_name", "changes")),
            ensure_ascii=False,
        )
        self.assertNotIn("https://example.com/manual.pdf", serialized_logs)
        self.assertNotIn("signature=short-lived", serialized_logs)
        self.assertNotIn(file_attachment.object_name, serialized_logs)

    def test_access_rejects_body_and_maps_scoped_or_invalid_records(self):
        """访问请求拒绝额外参数，并稳定映射归属和异常历史数据。"""
        attachment = ProductAttachment.objects.create(
            product=self.product,
            source_type=ProductAttachment.SourceType.EXTERNAL_URL,
            name="外部说明书",
            external_url="https://example.com/manual.pdf",
        )
        other_product = Product.objects.create(sku="SKU-ACCESS-OTHER")
        access_url = f"{self.list_url}{attachment.pk}/access/"

        body_response = self.client.post(
            access_url,
            {"expires_in": 3600},
            format="json",
        )
        mismatched_response = self.client.post(
            f"/api/products/{other_product.pk}/attachments/"
            f"{attachment.pk}/access/",
            {},
            format="json",
        )
        invalid_file = ProductAttachment.objects.create(
            product=self.product,
            source_type=ProductAttachment.SourceType.FILE,
            name="异常文件",
            object_name="products/attachments/../secret.pdf",
            original_filename="secret.pdf",
            mime_type="application/pdf",
            file_size=100,
        )
        invalid_response = self.client.post(
            f"{self.list_url}{invalid_file.pk}/access/",
            {},
            format="json",
        )

        self.assertEqual(body_response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            mismatched_response.status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(
            mismatched_response.data["code"],
            "product_attachment_not_found",
        )
        self.assertEqual(
            invalid_response.status_code,
            status.HTTP_503_SERVICE_UNAVAILABLE,
        )
        self.assertEqual(
            invalid_response.data["code"],
            "product_attachment_object_name_invalid",
        )
        failure_logs = OperationLog.objects.filter(
            action="product_attachments.access",
            result=OperationLog.Result.FAILED,
        ).order_by("id")
        self.assertEqual(failure_logs.count(), 2)
        self.assertEqual(
            [item.failure_code for item in failure_logs],
            [
                "product_attachment_not_found",
                "product_attachment_object_name_invalid",
            ],
        )
        self.assertEqual(
            [item.changes for item in failure_logs],
            [
                {"product_id": other_product.pk},
                {"product_id": self.product.pk},
            ],
        )

    def test_access_hides_internal_failures_and_closes_unreleased_file(self):
        """内部异常稳定脱敏，审计失败不会继续交付本地文件。"""
        access_url = f"{self.list_url}999/access/"
        resolver_secret = "secret-access-resolver"
        with patch(
            "apps.products.api.views.product_attachment_access."
            "resolve_product_attachment_access",
            side_effect=RuntimeError(resolver_secret),
        ):
            resolver_response = self.client.post(
                access_url,
                {},
                format="json",
            )

        self.assertEqual(
            resolver_response.status_code,
            status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
        self.assertEqual(
            resolver_response.data["code"],
            "product_attachment_access_failed",
        )
        self.assertNotIn(resolver_secret, str(resolver_response.data))
        failure_log = OperationLog.objects.get(
            action="product_attachments.access",
            result=OperationLog.Result.FAILED,
        )
        self.assertEqual(
            failure_log.failure_code,
            "product_attachment_access_failed",
        )

        local_file = MagicMock()
        local_result = ProductAttachmentAccessResult(
            attachment_id=999,
            product_id=self.product.pk,
            source_type=ProductAttachment.SourceType.FILE,
            attachment_type=ProductAttachment.AttachmentType.MANUAL,
            attachment_name="内部文件",
            access_type=ProductAttachmentAccessType.LOCAL_FILE,
            file=local_file,
            download_name="manual.pdf",
            mime_type="application/pdf",
            file_size=100,
        )
        audit_secret = "secret-access-audit"
        with (
            patch(
                "apps.products.api.views.product_attachment_access."
                "resolve_product_attachment_access",
                return_value=local_result,
            ),
            patch(
                "apps.products.api.views.product_attachment_access."
                "create_operation_log",
                side_effect=RuntimeError(audit_secret),
            ),
        ):
            audit_response = self.client.post(
                access_url,
                {},
                format="json",
            )

        self.assertEqual(
            audit_response.status_code,
            status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
        self.assertEqual(
            audit_response.data["code"],
            "product_attachment_access_failed",
        )
        self.assertNotIn(audit_secret, str(audit_response.data))
        local_file.close.assert_called_once_with()

    def test_view_and_manage_permissions_are_separate_and_denial_is_audited(self):
        """查看、管理和访问权限分离，权限拒绝定位准确目标。"""
        view_permission = Permission.objects.create(
            name="查看商品附件",
            code="products.view_attachments",
        )
        manage_permission = Permission.objects.create(
            name="管理商品附件",
            code="products.manage_attachments",
        )
        access_permission = Permission.objects.create(
            name="访问商品附件",
            code="products.access_attachments",
        )
        viewer = _create_user_with_permission(
            "AttachmentViewer",
            "attachment_viewer",
            view_permission,
        )
        manager = _create_user_with_permission(
            "AttachmentManager",
            "attachment_manager",
            manage_permission,
        )
        accessor = _create_user_with_permission(
            "AttachmentAccessor",
            "attachment_accessor",
            access_permission,
        )
        attachment = ProductAttachment.objects.create(
            product=self.product,
            source_type=ProductAttachment.SourceType.EXTERNAL_URL,
            name="权限测试附件",
            external_url="https://example.com/access",
        )
        access_url = f"{self.list_url}{attachment.pk}/access/"

        self.client.force_authenticate(viewer)
        view_response = self.client.get(self.list_url)
        denied_create = self.client.post(
            self.list_url,
            {
                "source_type": "external_url",
                "name": "无权限创建",
                "external_url": "https://example.com/denied",
            },
            format="json",
        )
        denied_access = self.client.post(access_url, {}, format="json")
        denied_update = self.client.patch(
            f"{self.list_url}{attachment.pk}/",
            {"name": "无权限修改"},
            format="json",
        )

        self.client.force_authenticate(manager)
        create_response = self.client.post(
            self.list_url,
            {
                "source_type": "external_url",
                "name": "允许创建",
                "external_url": "https://example.com/allowed",
            },
            format="json",
        )
        update_response = self.client.patch(
            f"{self.list_url}{attachment.pk}/",
            {"name": "允许修改"},
            format="json",
        )
        denied_view = self.client.get(self.list_url)

        self.client.force_authenticate(accessor)
        access_response = self.client.post(access_url, {}, format="json")

        self.assertEqual(view_response.status_code, status.HTTP_200_OK)
        self.assertEqual(denied_create.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(create_response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(denied_view.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(denied_access.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(denied_update.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(access_response.status_code, status.HTTP_200_OK)
        denial_log = OperationLog.objects.get(
            action="products.manage_attachments",
            result=OperationLog.Result.FAILED,
            target_type="product",
        )
        self.assertEqual(denial_log.target_type, "product")
        self.assertEqual(denial_log.target_id, str(self.product.pk))
        self.assertEqual(denial_log.failure_code, "rbac_permission_denied")
        access_denial_log = OperationLog.objects.get(
            action="products.access_attachments",
            result=OperationLog.Result.FAILED,
        )
        self.assertEqual(access_denial_log.target_type, "product_attachment")
        self.assertEqual(access_denial_log.target_id, str(attachment.pk))
        self.assertEqual(update_response.status_code, status.HTTP_200_OK)
        update_denial_log = OperationLog.objects.get(
            action="products.manage_attachments",
            result=OperationLog.Result.FAILED,
            target_type="product_attachment",
        )
        self.assertEqual(update_denial_log.target_id, str(attachment.pk))


def _assert_private_location_hidden(test_case, data):
    """普通附件结构不能包含任何存储或访问定位字段。"""
    for field in {
        "object_name",
        "external_url",
        "url",
        "access_url",
        "download_url",
    }:
        test_case.assertNotIn(field, data)


def _create_user(username, *, is_root=False, role=None):
    """创建商品附件接口测试用户。"""
    user = User(
        username=username,
        nickname=username,
        status=User.Status.ACTIVE,
        is_root=is_root,
        role=role,
    )
    user.set_password("SecurePassword123!")
    user.save()
    return user


def _create_user_with_permission(username, role_code, permission):
    """创建只拥有指定附件权限的普通用户。"""
    role = Role.objects.create(
        name=username,
        code=role_code,
        is_active=True,
    )
    role.permissions.add(permission)
    return _create_user(username, role=role)
