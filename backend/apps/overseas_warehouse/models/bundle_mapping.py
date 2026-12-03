"""
-*- coding: utf-8 -*-
@File  : bundle_mapping.py
@Author: 61ackPink
@Time  : 2026/12/02
@Desc  : 保存海外仓账号下的组合商品和子件用量
"""

from django.db import models

from apps.overseas_warehouse.models.connection import OverseasWarehouseConnection


class BundleMapping(models.Model):
    """记录一条海外仓连接下的组合商品。"""

    # 同一账号的多个仓库共用组合关系，查库存时再选具体仓库。
    connection = models.ForeignKey(
        OverseasWarehouseConnection,
        on_delete=models.CASCADE,
        related_name="bundle_mappings",
        verbose_name="海外仓连接",
    )
    external_id = models.CharField("服务商记录 ID", max_length=100)
    bundle_sku = models.CharField("组合 SKU", max_length=100)
    name = models.CharField("组合名称", max_length=200, blank=True)
    image_url = models.URLField("组合图片地址", max_length=2048, null=True, blank=True)
    # 元仓原始时间用于核对组合是否有改动。旧记录可以留空。
    source_created_at = models.DateTimeField("来源创建时间", null=True, blank=True)
    source_updated_at = models.DateTimeField("来源更新时间", null=True, blank=True)

    class Meta:
        db_table = "overseas_warehouse_bundle_mapping"
        verbose_name = "海外仓组合关系"
        verbose_name_plural = verbose_name
        constraints = [
            # 不同账号可能返回相同的记录 ID，所以连同连接一起判断是否重复。
            models.UniqueConstraint(
                fields=["connection", "external_id"],
                name="ow_bundle_connection_ext_uniq",
            ),
        ]


class BundleMappingItem(models.Model):
    """记录一个组合每套需要哪个子件、需要多少件。"""

    bundle = models.ForeignKey(
        BundleMapping,
        on_delete=models.CASCADE,
        related_name="items",
        verbose_name="组合关系",
    )
    customer_sku = models.CharField("子件客户 SKU", max_length=100)
    required_quantity = models.PositiveIntegerField("每套用量")
    image_url = models.URLField("子件图片地址", max_length=2048, null=True, blank=True)

    class Meta:
        db_table = "overseas_warehouse_bundle_mapping_item"
        verbose_name = "海外仓组合子件"
        verbose_name_plural = verbose_name
        constraints = [
            # 转换时已把相同 SKU 的用量合并，入库后每个子件只占一行。
            models.UniqueConstraint(
                fields=["bundle", "customer_sku"],
                name="ow_bundle_item_sku_uniq",
            ),
            # PositiveIntegerField 允许 0，但组一套至少要用一件该子件。
            models.CheckConstraint(
                condition=models.Q(required_quantity__gt=0),
                name="ow_bundle_item_qty_gt_zero",
            ),
        ]
