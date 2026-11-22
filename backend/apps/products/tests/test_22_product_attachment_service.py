"""
-*- coding: utf-8 -*-
@File  : test_22_product_attachment_service.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品附件创建、访问、修改和删除服务测试
"""

from io import BytesIO
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone

from apps.audit.models import OperationLog
from apps.products.constants import (
    PRODUCT_ATTACHMENT_MAX_COUNT,
    PRODUCT_ATTACHMENT_MAX_FILE_SIZE,
)
from apps.products.exceptions import (
    ProductAttachmentAccessError,
    ProductAttachmentManageError,
)
from apps.products.models import Product, ProductAttachment
from apps.products.services import (
    ProductAttachmentAccessType,
    create_product_external_attachment,
    create_product_file_attachment,
    delete_product_attachment,
    resolve_product_attachment_access,
    update_product_attachment_info,
)
from apps.users.models import User
from common.storage import (
    PendingStorageDeletion,
    PrivateStorageAccess,
    PrivateStorageAccessError,
    get_private_media_storage,
)


def _build_uploaded_file(name, content):
    """创建不依赖磁盘的附件上传文件。"""
    return SimpleUploadedFile(name, content)


def _build_office_file(name, required_member):
    """创建带必要成员的最小 Office Open XML 文件。"""
    content = BytesIO()
    with ZipFile(content, "w", ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "<Types />")
        archive.writestr(required_member, "<root />")
    return _build_uploaded_file(name, content.getvalue())


class ProductAttachmentServiceTests(TestCase):
    """附件、私有对象、商品修改人和日志保持一致。"""

    def setUp(self):
        self.operator = User.objects.create(
            username="AttachmentServiceRoot",
            nickname="附件服务测试",
            status=User.Status.ACTIVE,
            is_root=True,
        )
        self.product = Product.objects.create(
            sku="SKU-ATTACHMENT",
        )

    def _create_file_attachment(
        self,
        *,
        filename="manual.pdf",
        content=b"%PDF-1.7\ncontent",
    ):
        """复用最小合法文件附件，避免访问测试重复创建参数。"""
        return create_product_file_attachment(
            product_id=self.product.pk,
            uploaded_file=_build_uploaded_file(filename, content),
            attachment_type=ProductAttachment.AttachmentType.MANUAL,
            name=filename,
            operator=self.operator,
        )

    def _assert_access_error(
        self,
        attachment,
        expected_code,
        *,
        product_id=None,
    ):
        """断言访问解析返回指定稳定错误编码。"""
        with self.assertRaises(ProductAttachmentAccessError) as caught:
            resolve_product_attachment_access(
                product_id=product_id or self.product.pk,
                attachment_id=attachment.pk,
            )
        self.assertEqual(caught.exception.code, expected_code)
        return caught.exception

    def test_file_attachment_saves_private_object_and_safe_log(self):
        """实际文件写入私有存储并记录不含对象键的操作日志。"""
        uploaded_file = _build_uploaded_file(
            "..\\manual.PDF",
            b"%PDF-1.7\nminimal",
        )

        attachment = create_product_file_attachment(
            product_id=self.product.pk,
            uploaded_file=uploaded_file,
            attachment_type=ProductAttachment.AttachmentType.MANUAL,
            name=" 产品说明书 ",
            notes=" 中文版 ",
            operator=self.operator,
        )

        self.assertEqual(attachment.original_filename, "manual.PDF")
        self.assertEqual(attachment.mime_type, "application/pdf")
        self.assertEqual(attachment.name, "产品说明书")
        self.assertEqual(attachment.notes, "中文版")
        self.assertTrue(
            get_private_media_storage().exists(attachment.object_name)
        )
        self.product.refresh_from_db()
        self.assertEqual(self.product.updated_by, self.operator)
        operation_log = OperationLog.objects.get(
            action="product_attachments.create",
        )
        self.assertEqual(operation_log.target_id, str(attachment.pk))
        self.assertNotIn("object_name", operation_log.changes)
        self.assertNotIn("external_url", operation_log.changes)

    def test_external_attachment_accepts_http_and_allows_duplicates(self):
        """HTTP/HTTPS 外链允许重复保存为独立附件。"""
        created = [
            create_product_external_attachment(
                product_id=self.product.pk,
                external_url="https://example.com/manual.pdf",
                attachment_type=ProductAttachment.AttachmentType.MANUAL,
                name=f"外部说明书 {index}",
                operator=self.operator,
            )
            for index in range(2)
        ]

        self.assertEqual(len(created), 2)
        self.assertEqual(self.product.attachments.count(), 2)
        self.assertTrue(
            all(item.object_name == "" for item in created)
        )
        self.assertEqual(
            OperationLog.objects.filter(
                action="product_attachments.create",
            ).count(),
            2,
        )

    def test_all_confirmed_file_formats_are_accepted(self):
        """六种已确认格式通过真实内容特征校验。"""
        zip_content = BytesIO()
        with ZipFile(zip_content, "w") as archive:
            archive.writestr("readme.txt", "content")
        cases = [
            ("document.pdf", b"%PDF-1.7\ncontent", "application/pdf"),
            ("archive.zip", zip_content.getvalue(), "application/zip"),
            (
                "design.psd",
                b"8BPS\x00\x01content",
                "image/vnd.adobe.photoshop",
            ),
            (
                "source.ai",
                b"%!PS-Adobe-3.0\ncontent",
                "application/postscript",
            ),
            (
                "pdf-compatible.ai",
                b"%PDF-1.7\ncontent",
                "application/pdf",
            ),
            (
                "manual.docx",
                _build_office_file(
                    "manual.docx",
                    "word/document.xml",
                ).read(),
                (
                    "application/vnd.openxmlformats-officedocument."
                    "wordprocessingml.document"
                ),
            ),
            (
                "table.xlsx",
                _build_office_file(
                    "table.xlsx",
                    "xl/workbook.xml",
                ).read(),
                (
                    "application/vnd.openxmlformats-officedocument."
                    "spreadsheetml.sheet"
                ),
            ),
        ]

        for filename, content, expected_mime_type in cases:
            with self.subTest(filename=filename):
                attachment = create_product_file_attachment(
                    product_id=self.product.pk,
                    uploaded_file=_build_uploaded_file(filename, content),
                    attachment_type=ProductAttachment.AttachmentType.OTHER,
                    name=filename,
                    operator=self.operator,
                )
                self.assertTrue(attachment.object_name.endswith(
                    f".{filename.rsplit('.', 1)[1]}",
                ))
                self.assertEqual(
                    attachment.mime_type,
                    expected_mime_type,
                )

    def test_invalid_files_and_external_urls_are_rejected(self):
        """空文件、伪造格式、不支持格式和非 HTTP 外链被拒绝。"""
        oversized_file = _build_uploaded_file(
            "oversized.pdf",
            b"%PDF-1.7\ncontent",
        )
        oversized_file.size = PRODUCT_ATTACHMENT_MAX_FILE_SIZE + 1
        cases = [
            (
                lambda: create_product_file_attachment(
                    product_id=self.product.pk,
                    uploaded_file=_build_uploaded_file("empty.pdf", b""),
                    attachment_type=ProductAttachment.AttachmentType.OTHER,
                    name="空文件",
                    operator=self.operator,
                ),
                "product_attachment_file_empty",
            ),
            (
                lambda: create_product_file_attachment(
                    product_id=self.product.pk,
                    uploaded_file=_build_uploaded_file(
                        "fake.pdf",
                        b"not-pdf",
                    ),
                    attachment_type=ProductAttachment.AttachmentType.OTHER,
                    name="伪造文件",
                    operator=self.operator,
                ),
                "product_attachment_file_content_invalid",
            ),
            (
                lambda: create_product_file_attachment(
                    product_id=self.product.pk,
                    uploaded_file=_build_uploaded_file(
                        "script.exe",
                        b"MZcontent",
                    ),
                    attachment_type=ProductAttachment.AttachmentType.OTHER,
                    name="不支持文件",
                    operator=self.operator,
                ),
                "product_attachment_file_type_unsupported",
            ),
            (
                lambda: create_product_file_attachment(
                    product_id=self.product.pk,
                    uploaded_file=oversized_file,
                    attachment_type=ProductAttachment.AttachmentType.OTHER,
                    name="超大文件",
                    operator=self.operator,
                ),
                "product_attachment_file_too_large",
            ),
            (
                lambda: create_product_external_attachment(
                    product_id=self.product.pk,
                    external_url="ftp://example.com/manual.pdf",
                    attachment_type=ProductAttachment.AttachmentType.MANUAL,
                    name="FTP 链接",
                    operator=self.operator,
                ),
                "product_attachment_external_url_invalid",
            ),
        ]

        for create_attachment, expected_code in cases:
            with self.subTest(expected_code=expected_code):
                with self.assertRaises(
                    ProductAttachmentManageError,
                ) as context:
                    create_attachment()
                self.assertEqual(context.exception.code, expected_code)

        self.assertFalse(ProductAttachment.objects.exists())
        self.assertFalse(OperationLog.objects.exists())

    def test_attachment_limit_applies_to_both_sources(self):
        """实际文件与外链共享每个商品 100 条的数量上限。"""
        ProductAttachment.objects.bulk_create(
            [
                ProductAttachment(
                    product=self.product,
                    source_type=(
                        ProductAttachment.SourceType.EXTERNAL_URL
                    ),
                    name=f"附件 {index}",
                    external_url=f"https://example.com/{index}",
                )
                for index in range(PRODUCT_ATTACHMENT_MAX_COUNT)
            ]
        )

        with self.assertRaises(ProductAttachmentManageError) as context:
            create_product_external_attachment(
                product_id=self.product.pk,
                external_url="https://example.com/overflow",
                attachment_type=ProductAttachment.AttachmentType.OTHER,
                name="超出上限",
                operator=self.operator,
            )

        self.assertEqual(
            context.exception.code,
            "product_attachment_limit_exceeded",
        )

    @patch(
        "apps.products.services.product_attachment_service."
        "create_operation_log",
        side_effect=RuntimeError("audit failed"),
    )
    def test_audit_failure_rolls_back_record_and_removes_private_object(
        self,
        _mock_log,
    ):
        """日志失败时数据库回滚并补偿删除已经写入的私有对象。"""
        storage = get_private_media_storage()

        with patch.object(storage, "save", wraps=storage.save) as save_mock:
            with self.assertRaisesMessage(RuntimeError, "audit failed"):
                create_product_file_attachment(
                    product_id=self.product.pk,
                    uploaded_file=_build_uploaded_file(
                        "manual.pdf",
                        b"%PDF-1.7\ncontent",
                    ),
                    attachment_type=ProductAttachment.AttachmentType.MANUAL,
                    name="说明书",
                    operator=self.operator,
                )

        self.assertFalse(ProductAttachment.objects.exists())
        requested_object_name = save_mock.call_args.args[0]
        self.assertFalse(storage.exists(requested_object_name))

    def test_all_product_statuses_can_create_attachments(self):
        """草稿、正常和停用商品均可维护附件。"""
        for product_status in Product.Status.values:
            product = Product.objects.create(status=product_status)
            attachment = create_product_external_attachment(
                product_id=product.pk,
                external_url=f"https://example.com/{product_status}",
                attachment_type=ProductAttachment.AttachmentType.OTHER,
                name=product_status,
                operator=self.operator,
            )

            with self.subTest(product_status=product_status):
                self.assertEqual(attachment.product_id, product.pk)

    def test_update_attachment_info_keeps_file_location_and_safe_log(self):
        """展示信息原子更新，不改变文件定位且不记录备注内容。"""
        attachment = self._create_file_attachment()
        object_name = attachment.object_name
        original_filename = attachment.original_filename
        updater = User.objects.create(
            username="AttachmentUpdater",
            nickname="附件修改人",
            status=User.Status.ACTIVE,
        )
        OperationLog.objects.all().delete()

        updated = update_product_attachment_info(
            product_id=self.product.pk,
            attachment_id=attachment.pk,
            attachment_type=ProductAttachment.AttachmentType.TEST_REPORT,
            name=" 检测报告 ",
            notes=" secret attachment note ",
            operator=updater,
        )

        self.assertEqual(updated.name, "检测报告")
        self.assertEqual(
            updated.attachment_type,
            ProductAttachment.AttachmentType.TEST_REPORT,
        )
        self.assertEqual(updated.notes, "secret attachment note")
        self.assertEqual(updated.object_name, object_name)
        self.assertEqual(updated.original_filename, original_filename)
        self.assertEqual(updated.updated_by, updater)
        self.product.refresh_from_db()
        self.assertEqual(self.product.updated_by, updater)
        operation_log = OperationLog.objects.get(
            action="product_attachments.update",
        )
        self.assertEqual(operation_log.target_id, str(attachment.pk))
        self.assertEqual(operation_log.target_name, "检测报告")
        self.assertEqual(operation_log.changes["notes_changed"], True)
        self.assertNotIn("secret attachment note", str(operation_log.changes))
        self.assertNotIn(object_name, str(operation_log.changes))

    def test_update_attachment_info_rejects_invalid_or_scoped_changes(self):
        """空修改、无变化、不可变字段和跨商品修改均稳定拒绝。"""
        attachment = create_product_external_attachment(
            product_id=self.product.pk,
            external_url="https://example.com/manual.pdf",
            attachment_type=ProductAttachment.AttachmentType.MANUAL,
            name="外部说明书",
            operator=self.operator,
        )
        other_product = Product.objects.create(sku="SKU-UPDATE-OTHER")
        cases = [
            ({}, "product_attachment_update_empty", self.product.pk),
            (
                {"name": "外部说明书"},
                "product_attachment_not_changed",
                self.product.pk,
            ),
            (
                {"external_url": "https://example.com/changed.pdf"},
                "product_attachment_update_fields_invalid",
                self.product.pk,
            ),
            (
                {"name": ""},
                "product_attachment_name_required",
                self.product.pk,
            ),
            (
                {"attachment_type": "invalid"},
                "product_attachment_type_invalid",
                self.product.pk,
            ),
            (
                {"name": "跨商品修改"},
                "product_attachment_not_found",
                other_product.pk,
            ),
        ]

        for data, expected_code, product_id in cases:
            with self.subTest(expected_code=expected_code):
                with self.assertRaises(
                    ProductAttachmentManageError,
                ) as context:
                    update_product_attachment_info(
                        product_id=product_id,
                        attachment_id=attachment.pk,
                        operator=self.operator,
                        **data,
                    )
                self.assertEqual(context.exception.code, expected_code)

        attachment.refresh_from_db()
        self.assertEqual(
            attachment.external_url,
            "https://example.com/manual.pdf",
        )
        self.assertEqual(attachment.name, "外部说明书")

    @patch(
        "apps.products.services.product_attachment_update_service."
        "create_operation_log",
        side_effect=RuntimeError("audit failed"),
    )
    def test_update_attachment_audit_failure_rolls_back(self, _mock_log):
        """修改日志失败时附件和商品修改人一起回滚。"""
        attachment = self._create_file_attachment()
        updater = User.objects.create(
            username="AttachmentRollbackUpdater",
            status=User.Status.ACTIVE,
        )

        with self.assertRaisesMessage(RuntimeError, "audit failed"):
            update_product_attachment_info(
                product_id=self.product.pk,
                attachment_id=attachment.pk,
                name="回滚后的名称",
                operator=updater,
            )

        attachment.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(attachment.name, "manual.pdf")
        self.assertEqual(attachment.updated_by, self.operator)
        self.assertEqual(self.product.updated_by, self.operator)

    def test_delete_file_attachment_cleans_object_after_commit(self):
        """文件附件提交删除后清理对象，并保留脱敏审计快照。"""
        attachment = self._create_file_attachment()
        attachment_id = attachment.pk
        object_name = attachment.object_name
        storage = get_private_media_storage()
        deleter = User.objects.create(
            username="AttachmentDeleter",
            status=User.Status.ACTIVE,
        )
        OperationLog.objects.all().delete()

        with self.captureOnCommitCallbacks(execute=True):
            snapshot = delete_product_attachment(
                product_id=self.product.pk,
                attachment_id=attachment_id,
                operator=deleter,
            )

        self.assertFalse(
            ProductAttachment.objects.filter(pk=attachment_id).exists()
        )
        self.assertFalse(storage.exists(object_name))
        self.assertEqual(snapshot["id"], attachment_id)
        self.assertNotIn("object_name", snapshot)
        self.assertNotIn("external_url", snapshot)
        self.assertNotIn("notes", snapshot)
        self.product.refresh_from_db()
        self.assertEqual(self.product.updated_by, deleter)
        operation_log = OperationLog.objects.get(
            action="product_attachments.delete",
        )
        self.assertEqual(operation_log.target_id, str(attachment_id))
        self.assertNotIn(object_name, str(operation_log.changes))

    def test_delete_external_attachment_skips_storage_cleanup(self):
        """外链附件只删除数据库记录，不执行私有对象清理。"""
        attachment = create_product_external_attachment(
            product_id=self.product.pk,
            external_url="https://example.com/delete-manual.pdf",
            attachment_type=ProductAttachment.AttachmentType.MANUAL,
            name="待删除外链",
            operator=self.operator,
        )
        OperationLog.objects.all().delete()

        with patch(
            "apps.products.services.product_attachment_delete_service."
            "delete_storage_object_safely",
        ) as mocked_delete:
            with self.captureOnCommitCallbacks(execute=True):
                snapshot = delete_product_attachment(
                    product_id=self.product.pk,
                    attachment_id=attachment.pk,
                    operator=self.operator,
                )

        self.assertFalse(
            ProductAttachment.objects.filter(pk=attachment.pk).exists()
        )
        self.assertTrue(snapshot["has_external_url"])
        self.assertNotIn(
            "https://example.com/delete-manual.pdf",
            str(snapshot),
        )
        mocked_delete.assert_not_called()

    def test_delete_storage_failure_registers_cleanup_task(self):
        """记录删除已提交后，存储失败登记稳定对象定位供重试。"""
        attachment = self._create_file_attachment()
        attachment_id = attachment.pk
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
                    delete_product_attachment(
                        product_id=self.product.pk,
                        attachment_id=attachment_id,
                        operator=self.operator,
                    )

        self.assertFalse(
            ProductAttachment.objects.filter(pk=attachment_id).exists()
        )
        pending_deletion = PendingStorageDeletion.objects.get()
        self.assertEqual(
            pending_deletion.storage_alias,
            "private_media",
        )
        self.assertEqual(pending_deletion.object_name, object_name)
        self.assertNotIn("secret", pending_deletion.last_error)

    @patch(
        "apps.products.services.product_attachment_delete_service."
        "create_operation_log",
        side_effect=RuntimeError("delete audit failed"),
    )
    def test_delete_audit_failure_keeps_record_and_object(self, _mock_log):
        """删除日志失败时数据库回滚，也不调度实际文件清理。"""
        attachment = self._create_file_attachment()
        object_name = attachment.object_name
        storage = get_private_media_storage()

        with self.captureOnCommitCallbacks(execute=True) as callbacks:
            with self.assertRaisesMessage(
                RuntimeError,
                "delete audit failed",
            ):
                delete_product_attachment(
                    product_id=self.product.pk,
                    attachment_id=attachment.pk,
                    operator=self.operator,
                )

        self.assertEqual(callbacks, [])
        self.assertTrue(
            ProductAttachment.objects.filter(pk=attachment.pk).exists()
        )
        self.assertTrue(storage.exists(object_name))

    def test_delete_rejects_cross_product_and_invalid_object_name(self):
        """跨商品删除和异常历史对象键均稳定拒绝且保留记录。"""
        attachment = self._create_file_attachment()
        other_product = Product.objects.create(sku="SKU-DELETE-OTHER")

        with self.assertRaises(ProductAttachmentManageError) as caught:
            delete_product_attachment(
                product_id=other_product.pk,
                attachment_id=attachment.pk,
                operator=self.operator,
            )
        self.assertEqual(
            caught.exception.code,
            "product_attachment_not_found",
        )

        ProductAttachment.objects.filter(pk=attachment.pk).update(
            object_name="products/attachments/../secret.pdf",
        )
        with self.assertRaises(ProductAttachmentManageError) as caught:
            delete_product_attachment(
                product_id=self.product.pk,
                attachment_id=attachment.pk,
                operator=self.operator,
            )
        self.assertEqual(
            caught.exception.code,
            "product_attachment_object_name_invalid",
        )
        self.assertTrue(
            ProductAttachment.objects.filter(pk=attachment.pk).exists()
        )

    def test_access_resolves_external_url_and_protected_local_file(self):
        """外链直接返回，测试私有存储通过受保护文件流交付。"""
        external_attachment = create_product_external_attachment(
            product_id=self.product.pk,
            external_url="https://example.com/manual.pdf",
            attachment_type=ProductAttachment.AttachmentType.MANUAL,
            name="外部说明书",
            operator=self.operator,
        )
        file_attachment = self._create_file_attachment(
            content=b"%PDF-1.7\nprotected-content",
        )

        external_access = resolve_product_attachment_access(
            product_id=self.product.pk,
            attachment_id=external_attachment.pk,
        )
        local_access = resolve_product_attachment_access(
            product_id=self.product.pk,
            attachment_id=file_attachment.pk,
        )

        self.assertEqual(
            external_access.access_type,
            ProductAttachmentAccessType.EXTERNAL_URL,
        )
        self.assertEqual(
            external_access.url,
            "https://example.com/manual.pdf",
        )
        self.assertEqual(
            local_access.access_type,
            ProductAttachmentAccessType.LOCAL_FILE,
        )
        self.assertEqual(local_access.download_name, "manual.pdf")
        try:
            self.assertEqual(
                local_access.file.read(),
                b"%PDF-1.7\nprotected-content",
            )
        finally:
            local_access.file.close()

    @patch(
        "apps.products.services.product_attachment_access_service."
        "create_private_storage_access",
    )
    def test_access_prefers_short_lived_signed_url(self, mocked_access):
        """支持签名的私有后端只返回短期地址，不打开文件流。"""
        attachment = self._create_file_attachment(
            filename="design.ai",
            content=b"%!PS-Adobe-3.0\ncontent",
        )
        expires_at = timezone.now()
        mocked_access.return_value = PrivateStorageAccess(
            url="https://private.example/file?signature=short-lived",
            expires_at=expires_at,
        )

        result = resolve_product_attachment_access(
            product_id=self.product.pk,
            attachment_id=attachment.pk,
        )

        self.assertEqual(
            result.access_type,
            ProductAttachmentAccessType.SIGNED_URL,
        )
        self.assertEqual(result.expires_at, expires_at)
        self.assertIsNone(result.file)
        mocked_access.assert_called_once_with(
            attachment.object_name,
            download_name="design.ai",
        )

    def test_access_scopes_attachment_and_reports_missing_private_file(self):
        """跨商品、异常对象键和丢失文件均返回稳定错误。"""
        attachment = self._create_file_attachment()
        other_product = Product.objects.create(sku="SKU-OTHER-ACCESS")

        self._assert_access_error(
            attachment,
            "product_attachment_not_found",
            product_id=other_product.pk,
        )

        ProductAttachment.objects.filter(pk=attachment.pk).update(
            object_name="products/attachments/../secret.pdf",
        )
        attachment.refresh_from_db()
        self._assert_access_error(
            attachment,
            "product_attachment_object_name_invalid",
        )

        ProductAttachment.objects.filter(pk=attachment.pk).update(
            object_name="products/attachments/2026/11/missing.pdf",
        )
        attachment.refresh_from_db()
        get_private_media_storage().delete(attachment.object_name)
        self._assert_access_error(
            attachment,
            "product_attachment_file_missing",
        )

        invalid_external = ProductAttachment.objects.create(
            product=self.product,
            source_type=ProductAttachment.SourceType.EXTERNAL_URL,
            name="异常外链",
            external_url="javascript:alert(1)",
        )
        self._assert_access_error(
            invalid_external,
            "product_attachment_external_url_invalid",
        )

    @patch(
        "apps.products.services.product_attachment_access_service."
        "create_private_storage_access",
        side_effect=PrivateStorageAccessError(
            "provider token secret",
            code="private_storage_access_failed",
        ),
    )
    def test_access_hides_private_provider_failure(self, _mocked_access):
        """签名供应商错误转换为不含底层内容的稳定业务错误。"""
        caught = self._assert_access_error(
            self._create_file_attachment(),
            "product_attachment_access_unavailable",
        )
        self.assertNotIn("secret", str(caught))
