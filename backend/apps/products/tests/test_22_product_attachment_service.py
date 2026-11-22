"""
-*- coding: utf-8 -*-
@File  : test_22_product_attachment_service.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品附件文件校验与创建服务测试
"""

from io import BytesIO
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase

from apps.audit.models import OperationLog
from apps.products.constants import (
    PRODUCT_ATTACHMENT_MAX_COUNT,
    PRODUCT_ATTACHMENT_MAX_FILE_SIZE,
)
from apps.products.exceptions import ProductAttachmentManageError
from apps.products.models import Product, ProductAttachment
from apps.products.services import (
    create_product_external_attachment,
    create_product_file_attachment,
)
from apps.users.models import User
from common.storage import get_private_media_storage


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
