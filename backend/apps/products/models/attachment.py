"""
-*- coding: utf-8 -*-
@File  : attachment.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品私有文件与外部链接附件模型
"""

from pathlib import PurePosixPath

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class ProductAttachment(models.Model):
    """直接归属于一个商品的私有文件或外部链接附件。"""

    class SourceType(models.TextChoices):
        FILE = "file", "实际文件"
        EXTERNAL_URL = "external_url", "外部链接"

    class AttachmentType(models.TextChoices):
        PRODUCT_IMAGES = "product_images", "商品套图"
        DESIGN_SOURCE = "design_source", "设计源文件"
        MANUAL = "manual", "产品说明书"
        TEST_REPORT = "test_report", "检测报告"
        OTHER = "other", "其他资料"

    product = models.ForeignKey(
        "products.Product",
        verbose_name="商品",
        on_delete=models.CASCADE,
        related_name="attachments",
    )
    source_type = models.CharField(
        "附件来源",
        max_length=20,
        choices=SourceType.choices,
    )
    attachment_type = models.CharField(
        "附件类型",
        max_length=30,
        choices=AttachmentType.choices,
        default=AttachmentType.OTHER,
    )
    name = models.CharField(
        "附件名称",
        max_length=255,
    )
    object_name = models.CharField(
        "私有文件对象键",
        max_length=255,
        blank=True,
        help_text="只保存 private_media 中的对象键，不保存签名地址。",
    )
    external_url = models.URLField(
        "外部下载地址",
        max_length=1000,
        blank=True,
    )
    original_filename = models.CharField(
        "原始文件名",
        max_length=255,
        blank=True,
    )
    mime_type = models.CharField(
        "MIME 类型",
        max_length=100,
        blank=True,
    )
    file_size = models.PositiveBigIntegerField(
        "文件大小",
        null=True,
        blank=True,
        help_text="单位为字节；外部链接附件不保存文件大小。",
    )
    notes = models.TextField(
        "附件备注",
        blank=True,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="创建人",
        on_delete=models.SET_NULL,
        related_name="created_product_attachments",
        null=True,
        blank=True,
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="最后修改人",
        on_delete=models.SET_NULL,
        related_name="updated_product_attachments",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(
        "创建时间",
        auto_now_add=True,
    )
    updated_at = models.DateTimeField(
        "更新时间",
        auto_now=True,
    )

    class Meta:
        db_table = "products_product_attachment"
        verbose_name = "商品附件"
        verbose_name_plural = "商品附件"
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    (
                        models.Q(source_type="file")
                        & ~models.Q(object_name="")
                        & models.Q(
                            object_name__startswith=(
                                "products/attachments/"
                            )
                        )
                        & models.Q(external_url="")
                    )
                    | (
                        models.Q(source_type="external_url")
                        & models.Q(object_name="")
                        & ~models.Q(external_url="")
                    )
                ),
                name="prod_attach_source_ck",
            ),
            models.CheckConstraint(
                condition=(
                    (
                        models.Q(source_type="file")
                        & ~models.Q(original_filename="")
                        & ~models.Q(mime_type="")
                        & models.Q(file_size__gt=0)
                    )
                    | (
                        models.Q(source_type="external_url")
                        & models.Q(original_filename="")
                        & models.Q(mime_type="")
                        & models.Q(file_size__isnull=True)
                    )
                ),
                name="prod_attach_metadata_ck",
            ),
            models.CheckConstraint(
                condition=~models.Q(name=""),
                name="prod_attach_name_ck",
            ),
        ]
        indexes = [
            models.Index(
                fields=["product", "attachment_type", "-created_at"],
                name="prod_att_type_created_idx",
            ),
            models.Index(
                fields=["created_by", "-created_at"],
                name="prod_att_creator_idx",
            ),
        ]

    def __str__(self):
        """返回附件显示名称。"""
        return self.name or f"商品附件 {self.pk or '-'}"

    def clean(self):
        """文件与外部链接严格二选一，并校验文件元数据。"""
        self._normalize_fields()
        super().clean()
        errors = {}
        normalized_object_name = self.object_name
        object_path = PurePosixPath(normalized_object_name)
        has_object = bool(normalized_object_name)
        has_external_url = bool(self.external_url)

        if self.source_type == self.SourceType.FILE:
            if not has_object:
                errors["object_name"] = "实际文件附件必须填写对象键。"
            elif (
                object_path.is_absolute()
                or ".." in object_path.parts
                or not normalized_object_name.startswith(
                    "products/attachments/"
                )
                or normalized_object_name.endswith("/")
            ):
                errors["object_name"] = "实际文件附件对象键不合法。"
            if has_external_url:
                errors["external_url"] = "实际文件附件不能填写外部链接。"
            if not self.original_filename:
                errors["original_filename"] = "实际文件附件必须保存原始文件名。"
            if not self.mime_type:
                errors["mime_type"] = "实际文件附件必须保存 MIME 类型。"
            if not self.file_size or self.file_size <= 0:
                errors["file_size"] = "实际文件附件必须保存正数文件大小。"
        elif self.source_type == self.SourceType.EXTERNAL_URL:
            if has_object:
                errors["object_name"] = "外部链接附件不能填写文件对象键。"
            if not has_external_url:
                errors["external_url"] = "外部链接附件必须填写下载地址。"
            if self.original_filename:
                errors["original_filename"] = "外部链接附件不能填写原始文件名。"
            if self.mime_type:
                errors["mime_type"] = "外部链接附件不能填写 MIME 类型。"
            if self.file_size is not None:
                errors["file_size"] = "外部链接附件不能填写文件大小。"
        else:
            errors["source_type"] = "商品附件来源无效。"

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        """清理展示文本、对象键、文件名和 MIME 类型。"""
        self._normalize_fields()
        super().save(*args, **kwargs)

    def _normalize_fields(self):
        """在模型校验和保存前统一清理附件文本。"""
        self.name = (self.name or "").strip()
        self.object_name = (self.object_name or "").strip().replace(
            "\\",
            "/",
        )
        self.external_url = (self.external_url or "").strip()
        normalized_filename = (self.original_filename or "").replace(
            "\\",
            "/",
        )
        self.original_filename = PurePosixPath(
            normalized_filename
        ).name.strip()[:255]
        self.mime_type = (self.mime_type or "").strip().lower()
        self.notes = (self.notes or "").strip()
