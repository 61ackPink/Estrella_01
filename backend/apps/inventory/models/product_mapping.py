"""
-*- coding: utf-8 -*-
@File  : product_mapping.py
@Author: 61ackPink
@Time : 2026/12/15 16:05
@Desc : 数据模型：保存海外仓商品与内部商品主档的关联关系
"""

from django.conf import settings
from django.db import models


class ProductMapping(models.Model):
    """保存第三方连接下海外仓商品与内部商品的关联关系。"""

    # 海外仓商品信息。
    connection = models.ForeignKey(
        "integrations.IntegrationConnection",
        on_delete=models.PROTECT,
        related_name="product_mappings",
        verbose_name="所属连接",
    )
    site_code = models.CharField("国家站点编码", max_length=100)
    product_sku = models.CharField("海外仓商品 SKU", max_length=100)

    # 内部商品主档。
    product = models.ForeignKey(
        "products.Product",
        on_delete=models.PROTECT,
        related_name="product_mappings",
        verbose_name="内部商品",
    )

    # 关联记录信息。
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="created_product_mappings",
        verbose_name="创建人",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        db_table = "inventory_product_mappings"
        verbose_name = "海外仓商品关联"
        verbose_name_plural = verbose_name

        constraints = [
            # 同一连接、同一站点下，一个海外仓商品只能关联一个内部商品。
            models.UniqueConstraint(
                fields=["connection", "site_code", "product_sku"],
                name="inv_map_site_sku_uniq",
            ),

            # 同一连接、同一站点下，一个内部商品只能关联一个海外仓商品。
            models.UniqueConstraint(
                fields=["connection", "site_code", "product"],
                name="inv_map_site_product_uniq",
            ),
        ]