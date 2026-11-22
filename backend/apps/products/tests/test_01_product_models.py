"""
-*- coding: utf-8 -*-
@File  : test_01_product_models.py
@Author: 61ackPink
@Time  : 2026/11/20
@Desc  : 商品领域模型和数据库约束测试
"""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.test import TestCase

from apps.assets.models import ImageAsset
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
from apps.products.models.category import (
    UNCATEGORIZED_CATEGORY_CODE,
)


class ProductModelTests(TestCase):
    """商品主档和系统初始化数据保持稳定。"""

    def test_uncategorized_category_is_created_by_migration(self):
        """新数据库必须存在不可混淆的系统“未分类”。"""
        category = ProductCategory.objects.get(
            code=UNCATEGORIZED_CATEGORY_CODE,
        )

        self.assertEqual(category.name, "未分类")
        self.assertTrue(category.is_system)
        self.assertTrue(category.is_active)

    def test_blank_sku_is_saved_as_null(self):
        """多个草稿可以没有 SKU，空字符串不能占用唯一值。"""
        first = Product.objects.create(sku="   ")
        second = Product.objects.create(sku="")

        self.assertIsNone(first.sku)
        self.assertIsNone(second.sku)

    def test_sku_is_unique_without_case_difference(self):
        """SKU 大小写不同也不能代表两个商品。"""
        Product.objects.create(sku="Set-001")

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Product.objects.create(sku="set-001")

    def test_dimensions_must_be_positive(self):
        """尺寸和重量不能保存为零或负数。"""
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Product.objects.create(length_cm=Decimal("0"))


class ProductCategoryModelTests(TestCase):
    """商品分类关系必须有稳定主分类顺序。"""

    def setUp(self):
        self.product = Product.objects.create(name_zh="测试商品")
        self.first_category = ProductCategory.objects.create(
            name="礼盒",
        )
        self.second_category = ProductCategory.objects.create(
            name="节日用品",
        )

    def test_first_ordered_category_is_primary(self):
        """排序值为零的分类就是商品主分类。"""
        ProductCategoryRelation.objects.create(
            product=self.product,
            category=self.first_category,
            sort_order=0,
        )
        ProductCategoryRelation.objects.create(
            product=self.product,
            category=self.second_category,
            sort_order=1,
        )

        relations = list(self.product.category_relations.all())

        self.assertEqual(relations[0].category, self.first_category)
        self.assertEqual(relations[1].category, self.second_category)

    def test_category_relation_order_is_unique_per_product(self):
        """一个商品不能同时存在两个主分类。"""
        ProductCategoryRelation.objects.create(
            product=self.product,
            category=self.first_category,
            sort_order=0,
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ProductCategoryRelation.objects.create(
                    product=self.product,
                    category=self.second_category,
                    sort_order=0,
                )

    def test_category_in_use_requires_service_controlled_delete(self):
        """分类不能绕过回退规则直接从数据库删除。"""
        ProductCategoryRelation.objects.create(
            product=self.product,
            category=self.first_category,
            sort_order=0,
        )

        with self.assertRaises(ProtectedError):
            self.first_category.delete()

    def test_category_name_is_unique_without_case_difference(self):
        """英文分类名称也按不区分大小写保证唯一。"""
        ProductCategory.objects.create(name="Gift")

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ProductCategory.objects.create(name="gift")


class ProductTagModelTests(TestCase):
    """删除标签只解除关系，不删除商品。"""

    def test_deleting_tag_cascades_relation_only(self):
        product = Product.objects.create(name_zh="测试商品")
        tag = ProductTag.objects.create(name="新品")
        ProductTagRelation.objects.create(
            product=product,
            tag=tag,
        )

        tag.delete()

        self.assertTrue(Product.objects.filter(pk=product.pk).exists())
        self.assertFalse(
            ProductTagRelation.objects.filter(product=product).exists()
        )

    def test_tag_name_is_unique_without_case_difference(self):
        """英文标签名称也按不区分大小写保证唯一。"""
        ProductTag.objects.create(name="New")

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ProductTag.objects.create(name="new")


class ProductImageModelTests(TestCase):
    """商品只删除图片关系，公共图片资源受保护。"""

    def setUp(self):
        self.product = Product.objects.create(name_zh="测试商品")
        self.image_asset = ImageAsset.objects.create(
            file="assets/images/2026/11/test.jpg",
            original_filename="test.jpg",
            image_format=ImageAsset.Format.JPEG,
            mime_type="image/jpeg",
            file_size=100,
            width=10,
            height=10,
        )
        ProductImage.objects.create(
            product=self.product,
            image_asset=self.image_asset,
            sort_order=0,
        )

    def test_referenced_image_asset_cannot_be_deleted(self):
        """图片仍被商品使用时公共资源删除必须失败。"""
        with self.assertRaises(ProtectedError):
            self.image_asset.delete()

    def test_deleting_product_keeps_image_asset(self):
        """删除商品只级联关系，不删除公共图片。"""
        self.product.delete()

        self.assertFalse(ProductImage.objects.exists())
        self.assertTrue(
            ImageAsset.objects.filter(pk=self.image_asset.pk).exists()
        )


class ProductSensitiveInfoModelTests(TestCase):
    """敏感金额必须同时带有明确币种。"""

    def test_amount_and_currency_must_be_provided_together(self):
        product = Product.objects.create(name_zh="测试商品")
        sensitive_info = ProductSensitiveInfo(
            product=product,
            purchase_cost=Decimal("12.5000"),
        )

        with self.assertRaises(ValidationError):
            sensitive_info.full_clean()

    def test_currency_is_saved_in_uppercase(self):
        product = Product.objects.create(name_zh="测试商品")
        sensitive_info = ProductSensitiveInfo(
            product=product,
            purchase_cost=Decimal("12.5000"),
            purchase_currency="cny",
        )
        # 保存前的模型清理会将 API 层未来接收的币种统一为大写。
        sensitive_info.save()

        self.assertEqual(sensitive_info.purchase_currency, "CNY")

    def test_database_rejects_amount_without_currency(self):
        """绕过 full_clean 也不能保存没有币种的金额。"""
        product = Product.objects.create(name_zh="测试商品")

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ProductSensitiveInfo.objects.create(
                    product=product,
                    purchase_cost=Decimal("12.5000"),
                )


class ProductAttachmentModelTests(TestCase):
    """商品附件来源、元数据和商品归属保持一致。"""

    def setUp(self):
        self.product = Product.objects.create(name_zh="附件测试商品")

    def test_file_attachment_saves_private_object_metadata(self):
        """实际文件附件保存私有对象键并清理展示文本。"""
        attachment = ProductAttachment(
            product=self.product,
            source_type=ProductAttachment.SourceType.FILE,
            attachment_type=(
                ProductAttachment.AttachmentType.MANUAL
            ),
            name="  产品说明书  ",
            object_name=(
                "products\\attachments\\2026\\11\\manual.pdf"
            ),
            original_filename="..\\upload\\manual.pdf",
            mime_type="APPLICATION/PDF",
            file_size=1024,
            notes="  中文版本  ",
        )

        attachment.full_clean()
        attachment.save()

        self.assertEqual(attachment.name, "产品说明书")
        self.assertEqual(
            attachment.object_name,
            "products/attachments/2026/11/manual.pdf",
        )
        self.assertEqual(attachment.original_filename, "manual.pdf")
        self.assertEqual(attachment.mime_type, "application/pdf")
        self.assertEqual(attachment.notes, "中文版本")

    def test_external_attachment_has_no_file_metadata(self):
        """外部链接附件不保存私有对象键和伪造文件信息。"""
        attachment = ProductAttachment(
            product=self.product,
            source_type=ProductAttachment.SourceType.EXTERNAL_URL,
            attachment_type=(
                ProductAttachment.AttachmentType.DESIGN_SOURCE
            ),
            name="设计源文件",
            external_url="https://example.com/design-source",
        )

        attachment.full_clean()
        attachment.save()

        self.assertEqual(attachment.object_name, "")
        self.assertEqual(attachment.original_filename, "")
        self.assertEqual(attachment.mime_type, "")
        self.assertIsNone(attachment.file_size)

    def test_source_type_rejects_missing_or_mixed_content(self):
        """附件不能缺少来源，也不能同时保存文件和外部链接。"""
        invalid_attachments = [
            ProductAttachment(
                product=self.product,
                source_type=ProductAttachment.SourceType.FILE,
                name="缺少文件",
            ),
            ProductAttachment(
                product=self.product,
                source_type=ProductAttachment.SourceType.FILE,
                name="混合来源",
                object_name="products/attachments/file.pdf",
                external_url="https://example.com/file.pdf",
                original_filename="file.pdf",
                mime_type="application/pdf",
                file_size=100,
            ),
        ]

        for attachment in invalid_attachments:
            with self.subTest(name=attachment.name):
                with self.assertRaises(ValidationError):
                    attachment.full_clean()

    def test_database_constraints_reject_invalid_external_metadata(self):
        """绕过模型校验也不能给外部链接保存文件元数据。"""
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ProductAttachment.objects.create(
                    product=self.product,
                    source_type=(
                        ProductAttachment.SourceType.EXTERNAL_URL
                    ),
                    name="非法外部附件",
                    external_url="https://example.com/file",
                    original_filename="file.pdf",
                )

    def test_deleting_product_cascades_attachment_record(self):
        """商品附件是商品自有记录，商品删除时级联清理记录。"""
        ProductAttachment.objects.create(
            product=self.product,
            source_type=ProductAttachment.SourceType.EXTERNAL_URL,
            name="外部说明书",
            external_url="https://example.com/manual",
        )

        self.product.delete()

        self.assertFalse(ProductAttachment.objects.exists())
