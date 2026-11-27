"""
-*- coding: utf-8 -*-
@File  : models.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 海外仓服务商和国家站点模型
"""

from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models


code_validator = RegexValidator(
    regex=r"\A[a-z][a-z0-9_]*\Z",
    message="编码必须以小写字母开头，且只包含小写字母、数字和下划线。",
)
country_code_validator = RegexValidator(
    regex=r"\A[A-Z]{2}\Z",
    message="国家代码必须是两个大写英文字母。",
)


class InventoryProvider(models.Model):
    """平台维护的海外仓服务商。"""

    code = models.CharField(
        "服务商编码",
        max_length=50,
        unique=True,
        validators=[code_validator],
    )
    name = models.CharField("服务商名称", max_length=100)
    is_active = models.BooleanField("启用状态", default=True)
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        db_table = "inventory_provider"
        ordering = ["code"]
        verbose_name = "海外仓服务商"
        verbose_name_plural = verbose_name

    def __str__(self):
        return self.name


class InventorySite(models.Model):
    """服务商下的平台站点，站点编码独立于 ERP 标识。"""

    provider = models.ForeignKey(
        InventoryProvider,
        verbose_name="所属服务商",
        on_delete=models.PROTECT,
        related_name="sites",
    )
    code = models.CharField(
        "站点编码",
        max_length=50,
        validators=[code_validator],
    )
    name = models.CharField("站点名称", max_length=100)
    country_code = models.CharField(
        "国家代码",
        max_length=2,
        validators=[country_code_validator],
    )
    is_active = models.BooleanField("启用状态", default=True)
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        db_table = "inventory_site"
        ordering = ["provider_id", "code"]
        verbose_name = "海外仓国家站点"
        verbose_name_plural = verbose_name
        constraints = [
            models.UniqueConstraint(
                fields=["provider", "code"],
                name="inventory_site_provider_code_uniq",
            ),
        ]

    def __str__(self):
        return self.name


class InventoryConnection(models.Model):
    """一个服务商可以配置多个 ERP 账号，每个账号有自己的凭据引用。"""

    class Adapter(models.TextChoices):
        YUANCANG = "yuancang", "元仓"

    provider = models.ForeignKey(
        InventoryProvider,
        verbose_name="所属服务商",
        on_delete=models.PROTECT,
        related_name="connections",
    )
    code = models.CharField("连接编码", max_length=50, validators=[code_validator])
    name = models.CharField("连接名称", max_length=100)
    adapter = models.CharField("ERP 类型", max_length=32, choices=Adapter.choices)
    credential_profile = models.CharField(
        "凭据配置名称", max_length=32, validators=[code_validator],
    )
    is_active = models.BooleanField("启用状态", default=True)
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        db_table = "inventory_connection"
        ordering = ["provider_id", "code"]
        verbose_name = "海外仓 ERP 连接"
        verbose_name_plural = verbose_name
        constraints = [
            models.UniqueConstraint(
                fields=["provider", "code"],
                name="inventory_connection_provider_code_uniq",
            ),
        ]

    def __str__(self):
        return self.name


class InventoryStockSource(models.Model):
    """某个 ERP 账号下的一个仓库，可手工关联到平台站点。"""

    connection = models.ForeignKey(
        InventoryConnection, verbose_name="所属连接", on_delete=models.PROTECT,
        related_name="stock_sources",
    )
    site = models.ForeignKey(
        InventorySite, verbose_name="关联站点", on_delete=models.PROTECT,
        related_name="stock_sources", null=True, blank=True,
    )
    warehouse_code = models.CharField("ERP 仓库编码", max_length=100)
    external_site_code = models.CharField("ERP 站点编码", max_length=100, blank=True)
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        db_table = "inventory_stock_source"
        verbose_name = "库存来源"
        verbose_name_plural = verbose_name
        constraints = [
            models.UniqueConstraint(
                fields=["connection", "warehouse_code"],
                name="inventory_source_connection_warehouse_uniq",
            ),
        ]

    def clean(self):
        super().clean()
        # 同名仓库可能属于不同账号，绑定时要核对服务商。
        connection = getattr(self, "connection", None)
        site = getattr(self, "site", None)
        if connection and site and connection.provider_id != site.provider_id:
            raise ValidationError({"site": "关联站点与连接必须属于同一个服务商。"})


class InventoryStockSnapshot(models.Model):
    """留下一次完整仓库读取的结果，后续刷新失败时可以使用。"""

    source = models.ForeignKey(
        InventoryStockSource, verbose_name="库存来源", on_delete=models.PROTECT,
        related_name="snapshots",
    )
    fetched_at = models.DateTimeField("完整读取时间")
    account_fingerprint = models.CharField("账号识别标记", max_length=64, blank=True, default="")
    created_at = models.DateTimeField("入库时间", auto_now_add=True)

    class Meta:
        db_table = "inventory_stock_snapshot"
        verbose_name = "库存快照"
        verbose_name_plural = verbose_name
        ordering = ["-fetched_at", "-id"]
        indexes = [
            models.Index(fields=["source", "-fetched_at", "-id"], name="inv_snapshot_source_time_idx"),
        ]


class InventoryStockRecord(models.Model):
    """仓库快照中的一行，保留上游顺序和原始 SKU。"""

    snapshot = models.ForeignKey(
        InventoryStockSnapshot, verbose_name="库存快照", on_delete=models.CASCADE,
        related_name="records",
    )
    # 用行号区分记录。同一个 SKU 有多行时，不能只留最后一行。
    position = models.PositiveIntegerField("快照行号")
    external_sku = models.CharField("ERP 商品 SKU", max_length=200)
    external_site_code = models.CharField("该行 ERP 站点编码", max_length=100, blank=True)
    # 没返回的数量写 NULL，后面汇总时才能和真实的零区分。
    total = models.DecimalField("总库存", max_digits=30, decimal_places=8, null=True, blank=True)
    available = models.DecimalField("可用库存", max_digits=30, decimal_places=8, null=True, blank=True)
    waiting_for_shelf = models.DecimalField("待上架库存", max_digits=30, decimal_places=8, null=True, blank=True)
    preparing = models.DecimalField("备货数量", max_digits=30, decimal_places=8, null=True, blank=True)
    transferring = models.DecimalField("调拨数量", max_digits=30, decimal_places=8, null=True, blank=True)

    class Meta:
        db_table = "inventory_stock_record"
        verbose_name = "库存快照明细"
        verbose_name_plural = verbose_name
        ordering = ["position"]
        constraints = [
            models.UniqueConstraint(
                fields=["snapshot", "position"], name="inventory_record_snapshot_position_uniq",
            ),
        ]


class InventoryProductMapping(models.Model):
    """人工确认的外部 SKU 与内部商品关系。"""

    site = models.ForeignKey(
        InventorySite, verbose_name="平台站点", on_delete=models.PROTECT,
        related_name="product_mappings",
    )
    connection = models.ForeignKey(
        InventoryConnection, verbose_name="来源连接", on_delete=models.PROTECT,
        related_name="product_mappings",
    )
    account_fingerprint = models.CharField("来源账号标记", max_length=64)
    external_sku = models.CharField("ERP 商品 SKU", max_length=200)
    # 用原始 SKU 生成比较标记，避免 MySQL 把仅大小写不同的 SKU 当成同一个。
    external_sku_key = models.CharField("SKU 比较标记", max_length=64)
    product = models.ForeignKey(
        "products.Product", verbose_name="内部商品", on_delete=models.PROTECT,
        related_name="inventory_mappings",
    )
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        db_table = "inventory_product_mapping"
        verbose_name = "库存商品映射"
        verbose_name_plural = verbose_name
        ordering = ["site_id", "external_sku", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["site", "external_sku_key"], name="inventory_mapping_site_sku_uniq",
            ),
            models.UniqueConstraint(
                fields=["site", "product"], name="inventory_mapping_site_product_uniq",
            ),
        ]
