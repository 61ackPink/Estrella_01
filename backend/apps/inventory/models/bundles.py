"""
-*- coding: utf-8 -*-
@File  : bundles.py
@Author: 61ackPink
@Time : 2026/12/12 17:22
@Desc : 数据模型：保存第三方连接下的组合商品和子件用量
"""

from django.db import models


class BundleMapping(models.Model):
    """保存一条第三方连接下的组合商品。"""

    # 同一连接下的多个仓库共用组合关系。
    connection = models.ForeignKey(
        "integrations.IntegrationConnection",
        on_delete=models.PROTECT,
        related_name="bundle_mappings",
        verbose_name="所属连接",
    )
    external_id = models.CharField("服务商组合记录 ID", max_length=100)
    bundle_sku = models.CharField("组合 SKU", max_length=100)
    bundle_name = models.CharField("组合名称", max_length=255, null=True, blank=True)
    img_url = models.URLField("组合图片地址", max_length=2048, null=True, blank=True)
    creator = models.CharField("来源创建者", max_length=255, null=True, blank=True)

    # 保留服务商返回的状态原值。
    status = models.JSONField("来源状态", null=True, blank=True)
    source_created_at = models.DateTimeField("来源创建时间", null=True, blank=True)
    source_updated_at = models.DateTimeField("来源更新时间", null=True, blank=True)

    # 本地同步状态。
    is_active = models.BooleanField("是否有效", default=True)
    last_synced_at = models.DateTimeField("最后同步时间", null=True, blank=True)

    class Meta:
        db_table = "inventory_bundle_mapping"
        verbose_name = "组合关系"
        verbose_name_plural = verbose_name
        constraints = [
            # 不同连接可以返回相同的来源 ID。
            models.UniqueConstraint(
                fields=["connection", "external_id"],
                name="inv_bundle_connection_ext_uniq",
            ),
        ]


class BundleMappingItem(models.Model):
    """保存一个组合每套需要的子件和用量。"""

    bundle = models.ForeignKey(
        BundleMapping,
        on_delete=models.CASCADE,
        related_name="items",
        verbose_name="所属组合",
    )
    product_sku = models.CharField("子件 SKU", max_length=100)
    erp_sku = models.CharField("ERP SKU", max_length=100, null=True, blank=True)
    product_name = models.CharField("商品名称", max_length=255, null=True, blank=True)
    required_quantity = models.PositiveIntegerField("每套用量")
    img_url = models.URLField("子件图片地址", max_length=2048, null=True, blank=True)
    status = models.JSONField("来源状态", null=True, blank=True)

    class Meta:
        db_table = "inventory_bundle_mapping_item"
        verbose_name = "组合子件"
        verbose_name_plural = verbose_name
        constraints = [
            # mapper 已经合并重复子件，同一组合下每个 SKU 只保存一行。
            models.UniqueConstraint(
                fields=["bundle", "product_sku"],
                name="inv_bundle_item_sku_uniq",
            ),
            models.CheckConstraint(
                condition=models.Q(required_quantity__gt=0),
                name="inv_bundle_item_qty_gt_zero",
            ),
        ]



