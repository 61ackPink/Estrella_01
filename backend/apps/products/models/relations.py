"""
-*- coding: utf-8 -*-
@File  : relations.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品与分类、标签和图片的显式关系模型
"""

from django.db import models


class ProductCategoryRelation(models.Model):
    """保存商品分类顺序，排序第一项为主分类。"""

    product = models.ForeignKey(
        "products.Product",
        verbose_name="商品",
        on_delete=models.CASCADE,
        related_name="category_relations",
    )
    # 分类删除必须经过服务层补齐主分类或“未分类”，不能绕过规则直接级联。
    category = models.ForeignKey(
        "products.ProductCategory",
        verbose_name="商品分类",
        on_delete=models.PROTECT,
        related_name="product_relations",
    )
    sort_order = models.PositiveIntegerField(
        "排序值",
        default=0,
        help_text="同一商品中排序值为 0 的分类是主分类。",
    )
    created_at = models.DateTimeField(
        "创建时间",
        auto_now_add=True,
    )

    class Meta:
        db_table = "products_product_category_relation"
        verbose_name = "商品分类关系"
        verbose_name_plural = "商品分类关系"
        ordering = ["sort_order", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["product", "category"],
                name="prod_category_relation_uniq",
            ),
            models.UniqueConstraint(
                fields=["product", "sort_order"],
                name="prod_category_order_uniq",
            ),
        ]
        indexes = [
            models.Index(
                fields=["category", "product"],
                name="prod_category_lookup_idx",
            ),
        ]


class ProductTagRelation(models.Model):
    """商品与标签的显式多对多关系。"""

    product = models.ForeignKey(
        "products.Product",
        verbose_name="商品",
        on_delete=models.CASCADE,
        related_name="tag_relations",
    )
    # 标签删除只移除关系，不改变商品主档。
    tag = models.ForeignKey(
        "products.ProductTag",
        verbose_name="商品标签",
        on_delete=models.CASCADE,
        related_name="product_relations",
    )
    created_at = models.DateTimeField(
        "创建时间",
        auto_now_add=True,
    )

    class Meta:
        db_table = "products_product_tag_relation"
        verbose_name = "商品标签关系"
        verbose_name_plural = "商品标签关系"
        constraints = [
            models.UniqueConstraint(
                fields=["product", "tag"],
                name="prod_tag_relation_uniq",
            ),
        ]
        indexes = [
            models.Index(
                fields=["tag", "product"],
                name="prod_tag_lookup_idx",
            ),
        ]


class ProductImage(models.Model):
    """商品与公共图片资源的有序关联。"""

    product = models.ForeignKey(
        "products.Product",
        verbose_name="商品",
        on_delete=models.CASCADE,
        related_name="image_relations",
    )
    # 公共图片仍被任何商品使用时，图片资源本身不能被删除。
    image_asset = models.ForeignKey(
        "assets.ImageAsset",
        verbose_name="图片资源",
        on_delete=models.PROTECT,
        related_name="product_relations",
    )
    sort_order = models.PositiveIntegerField(
        "排序值",
        default=0,
        help_text="同一商品中排序值为 0 的图片是主图。",
    )
    created_at = models.DateTimeField(
        "创建时间",
        auto_now_add=True,
    )

    class Meta:
        db_table = "products_product_image"
        verbose_name = "商品图片关系"
        verbose_name_plural = "商品图片关系"
        ordering = ["sort_order", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["product", "image_asset"],
                name="prod_image_relation_uniq",
            ),
            models.UniqueConstraint(
                fields=["product", "sort_order"],
                name="prod_image_order_uniq",
            ),
        ]
        indexes = [
            models.Index(
                fields=["image_asset", "product"],
                name="prod_image_lookup_idx",
            ),
        ]
