"""
-*- coding: utf-8 -*-
@File  : stock_service.py
@Author: 61ackPink
@Time : 2026/12/9 14:50
@Desc : 查询并整理新版整仓库存
"""

import logging
from common.logging.timer import timer

from django.core.exceptions import ValidationError

from apps.integrations.warehouse.config import (
    field_config,
    provider_config
)
from apps.integrations.warehouse.error import ProductQueryError
from apps.integrations.warehouse.query import (
    get_products,
    get_stock
)
from apps.inventory.services.product_mapping_service import get_mappings
from apps.warehouse.models import Warehouse

logger = logging.getLogger(__name__)


def add_fields(rows: list[dict], *, match_field: str, values_by_key: dict, field_defaults: dict, ) -> list[dict]:
    """
    根据匹配字段，从另一份数据中补充一个或多个字段。

    Args:
        rows: 需要补充字段的数据列表。
        match_field: 两份数据之间用于匹配的字段名称。
        values_by_key: 按匹配字段建立的来源数据字典。
        field_defaults: 需要补充的字段名称及其默认值。

    Returns:
        补充字段后的原始数据列表。
    """

    # 1. 遍历需要补充字段的数据。
    for row in rows:

        # 2. 获取当前记录的匹配值，例如商品 SKU。
        match_value = row[match_field]

        # 3. 根据匹配值查找对应的来源记录。
        #    如果没有找到，则使用空字典。
        source = values_by_key.get(match_value, {})

        # 4. 遍历所有需要补充的字段。
        for field_name, default in field_defaults.items():
            # 获取来源记录中对应字段的值。
            value = source.get(field_name)

            # 5. 来源字段不存在或值为 None 时，使用默认值。
            #    保留 0、False 等有效数据。
            row[field_name] = default if value is None else value

    # 6. 返回补充字段后的数据列表。
    return rows


def _add_product_mappings(rows: list[dict], *, connection_id: int, site_code: str | None) -> list[dict]:
    """批量补充内部商品信息，未关联的库存明细保留原始数据。"""
    # 1. 按连接和站点批量查询本地关联，不依赖服务商商品列表是否读取成功。
    with timer(logger, "查询本地商品关联"):
        product_skus = {row["product_sku"] for row in rows}
        mappings = get_mappings(
            connection_id=connection_id,
            site_code=site_code,
            product_skus=product_skus,
        )

    # 2. 匹配时忽略首尾空格，返回时保留海外仓原始 SKU 和商品名称。
    with timer(logger, "补充商品关联字段"):
        mappings_by_sku = {}
        for sku in product_skus:
            mapping = mappings.get(sku.strip())
            if mapping is None:
                continue

            mappings_by_sku[sku] = {
                "mapping_id": mapping.pk,
                "product_id": mapping.product_id,
                "internal_sku": mapping.product.sku,
                "internal_name": mapping.product.name_zh,
                "is_mapped": True,
            }

        return add_fields(
            rows,
            match_field="product_sku",
            values_by_key=mappings_by_sku,
            field_defaults={
                "mapping_id": None,
                "product_id": None,
                "internal_sku": None,
                "internal_name": None,
                "is_mapped": False,
            },
        )


def get_warehouse_stock(*, connection_id: int, warehouse_id: int, include_mappings: bool = True) -> dict:
    """
    获取一条连接下指定仓库的全部库存，并补充商品信息。

    Args:
        connection_id: 第三方连接 ID。
        warehouse_id: 系统本地仓库 ID。
        include_mappings: 是否补充内部商品关联信息。

    Returns:
        包含连接 ID、仓库信息、库存总数、
        获取时间及库存明细的字典。
    """

    # 1. 查询本地仓库，核对仓库是否属于当前连接。
    with timer(logger, "查询本地仓库"):
        warehouse = Warehouse.objects.filter(
            pk=warehouse_id,
            connection_id=connection_id,
        ).first()

    if warehouse is None:
        raise ValidationError("该连接下没有这个仓库。", code="warehouse_not_available")

    # 2. 检查仓库是否启用。
    if not warehouse.is_enabled:
        raise ValidationError("该仓库已停用，请选择其他仓库。", code="warehouse_inactive")

    # 3. 使用海外仓的仓库编码查询全部库存。
    with timer(logger, "查询整仓库存"):
        connection, stock = get_stock(
            connection_id,
            warehouse.warehouse_code,
        )

    # 4. 根据系统库存字段配置，整理需要返回的库存明细。
    with timer(logger, "整理库存字段"):
        stock_fields = field_config["stock"]

        results = [
            {field_name: row[field_name] for field_name in stock_fields}
            for row in stock["results"]
        ]

    # 5. 获取当前服务商支持的查询功能。
    provider = provider_config.get(connection.provider_code, {})

    # 6. 有库存数据，并且当前服务商支持商品查询时，
    #    才需要请求商品列表。
    if results and provider.get("product"):

        try:
            # 查询当前连接下的全部商品。
            with timer(logger, "查询商品列表"):
                _, products = get_products(connection.pk)

        except ProductQueryError as exc:
            # 商品查询失败时记录警告，继续返回已有库存数据。
            logger.warning(
                "查询商品列表失败，跳过库存商品信息补充，连接 ID=%s，原因=%s",
                connection.pk,
                exc,
            )

        else:
            with timer(logger, "补充商品字段"):

                # 7. 以商品 SKU 作为字典的键，商品明细作为值。
                products_by_sku = {
                    product["product_sku"]: product
                    for product in products["results"]
                }

                # 8. 根据商品 SKU 匹配库存与商品，补充商品图片。
                results = add_fields(
                    results,
                    match_field="product_sku",
                    values_by_key=products_by_sku,
                    field_defaults={
                        "image_url": stock_fields["image_url"]["default"],
                    },
                )

    # 9. 组合库存只使用外部 SKU 和数量，跳过本地商品关联查询。
    if include_mappings and results:
        results = _add_product_mappings(results, connection_id=connection.pk, site_code=warehouse.site_code)

    # 10. 返回整理完成的仓库库存数据。
    return {
        "connection_id": connection.pk,
        "warehouse": {
            "id": warehouse.pk,
            "warehouse_code": warehouse.warehouse_code,
            "name": warehouse.name,
            "site_code": warehouse.site_code,
        },
        "count": stock["count"],
        "fetched_at": stock["fetched_at"],
        "results": results,
    }
