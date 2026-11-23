"""
-*- coding: utf-8 -*-
@File  : product.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品主档和敏感资料模型
"""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.db.models.functions import Lower


currency_validator = RegexValidator(
    regex=r"^[A-Z]{3}$",
    message="币种必须是三个大写英文字母。",
)


class Product(models.Model):
    """企业内部维护的稳定商品主档。"""

    class Status(models.TextChoices):
        DRAFT = "draft", "草稿"
        ACTIVE = "active", "正常"
        DISABLED = "disabled", "停用"

    sku = models.CharField(
        "内部 SKU",
        max_length=100,
        null=True,
        blank=True,
        help_text="草稿可以为空；正常商品必须填写。",
    )
    name_zh = models.CharField(
        "中文名称",
        max_length=200,
        blank=True,
    )
    name_en = models.CharField(
        "英文名称",
        max_length=200,
        blank=True,
    )
    description_zh = models.TextField(
        "中文描述",
        blank=True,
    )
    description_en = models.TextField(
        "英文描述",
        blank=True,
    )
    length_cm = models.DecimalField(
        "长度（cm）",
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
    )
    width_cm = models.DecimalField(
        "宽度（cm）",
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
    )
    height_cm = models.DecimalField(
        "高度（cm）",
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
    )
    weight_g = models.DecimalField(
        "重量（g）",
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )
    status = models.CharField(
        "商品状态",
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT,
    )
    categories = models.ManyToManyField(
        "products.ProductCategory",
        through="products.ProductCategoryRelation",
        related_name="products",
        blank=True,
    )
    tags = models.ManyToManyField(
        "products.ProductTag",
        through="products.ProductTagRelation",
        related_name="products",
        blank=True,
    )
    images = models.ManyToManyField(
        "assets.ImageAsset",
        through="products.ProductImage",
        related_name="products",
        blank=True,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="创建人",
        on_delete=models.SET_NULL,
        related_name="created_products",
        null=True,
        blank=True,
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="最后修改人",
        on_delete=models.SET_NULL,
        related_name="updated_products",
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
        verbose_name = "商品"
        verbose_name_plural = "商品"
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                Lower("sku"),
                name="prod_sku_ci_uniq",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(length_cm__isnull=True)
                    | models.Q(length_cm__gt=0)
                ),
                name="prod_length_positive",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(width_cm__isnull=True)
                    | models.Q(width_cm__gt=0)
                ),
                name="prod_width_positive",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(height_cm__isnull=True)
                    | models.Q(height_cm__gt=0)
                ),
                name="prod_height_positive",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(weight_g__isnull=True)
                    | models.Q(weight_g__gt=0)
                ),
                name="prod_weight_positive",
            ),
        ]
        indexes = [
            models.Index(
                fields=["status", "-created_at", "-id"],
                name="prod_status_created_idx",
            ),
            models.Index(
                fields=["-updated_at", "-id"],
                name="prod_updated_idx",
            ),
        ]

    def __str__(self):
        return self.sku or self.name_zh or f"商品 {self.pk or '-'}"

    def save(self, *args, **kwargs):
        """统一清理可搜索文本，空 SKU 保存为 NULL。"""
        self.sku = (self.sku or "").strip() or None
        self.name_zh = self.name_zh.strip()
        self.name_en = self.name_en.strip()
        self.description_zh = self.description_zh.strip()
        self.description_en = self.description_en.strip()
        super().save(*args, **kwargs)


class ProductSensitiveInfo(models.Model):
    """需要独立权限控制的商品采购和价格资料。"""

    product = models.OneToOneField(
        Product,
        verbose_name="商品",
        on_delete=models.CASCADE,
        related_name="sensitive_info",
    )
    purchase_cost = models.DecimalField(
        "采购成本",
        max_digits=14,
        decimal_places=4,
        null=True,
        blank=True,
    )
    purchase_currency = models.CharField(
        "采购成本币种",
        max_length=3,
        validators=[currency_validator],
        blank=True,
    )
    reference_price = models.DecimalField(
        "参考售价",
        max_digits=14,
        decimal_places=4,
        null=True,
        blank=True,
    )
    reference_currency = models.CharField(
        "参考售价币种",
        max_length=3,
        validators=[currency_validator],
        blank=True,
    )
    purchase_url = models.URLField(
        "采购链接",
        max_length=500,
        blank=True,
    )
    contact_phone = models.CharField(
        "联系电话",
        max_length=50,
        blank=True,
    )
    purchase_notes = models.TextField(
        "采购备注",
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
        db_table = "products_product_sensitive_info"
        verbose_name = "商品敏感资料"
        verbose_name_plural = "商品敏感资料"
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(purchase_cost__isnull=True)
                    | models.Q(purchase_cost__gt=0)
                ),
                name="prod_purchase_cost_positive",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(reference_price__isnull=True)
                    | models.Q(reference_price__gt=0)
                ),
                name="prod_reference_price_positive",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(
                        purchase_cost__isnull=True,
                        purchase_currency="",
                    )
                    | (
                        models.Q(purchase_cost__isnull=False)
                        & ~models.Q(purchase_currency="")
                    )
                ),
                name="prod_purchase_currency_pair",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(
                        reference_price__isnull=True,
                        reference_currency="",
                    )
                    | (
                        models.Q(reference_price__isnull=False)
                        & ~models.Q(reference_currency="")
                    )
                ),
                name="prod_reference_currency_pair",
            ),
        ]

    def clean(self):
        """金额和币种必须成对填写，避免产生无口径金额。"""
        super().clean()
        errors = {}

        if (self.purchase_cost is None) != (not self.purchase_currency):
            errors["purchase_currency"] = "采购成本和币种必须同时填写。"

        if (self.reference_price is None) != (not self.reference_currency):
            errors["reference_currency"] = "参考售价和币种必须同时填写。"

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        """币种统一为大写，其他文本只清理两侧空白。"""
        self.purchase_currency = self.purchase_currency.strip().upper()
        self.reference_currency = self.reference_currency.strip().upper()
        self.purchase_url = self.purchase_url.strip()
        self.contact_phone = self.contact_phone.strip()
        self.purchase_notes = self.purchase_notes.strip()
        super().save(*args, **kwargs)
