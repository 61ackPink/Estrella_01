"""
-*- coding: utf-8 -*-
@File  : adapter.py
@Author: 61ackPink
@Time  : 2026/11/28
@Desc  : 给库存模块提供元仓的统一查询入口
"""

from apps.overseas_warehouse.providers.contracts.product import ProductDetail
from apps.overseas_warehouse.providers.contracts.stock import StockPage, StockRecord
from apps.overseas_warehouse.providers.contracts.warehouse import WarehouseRecord

from .api.client import YuanCangClient
from .config import MAX_STOCK_PAGE_SIZE, load_config
from .services import products, stock, warehouses


class YuanCangAdapter:
    """库存模块从这里调用元仓。查法和字段转换交给对应的文件。"""

    def __init__(self, credential_profile):
        self.config = load_config(credential_profile)
        self.client = YuanCangClient(self.config)

    @property
    def account_fingerprint(self):
        return self.config.account_fingerprint

    def check_connection(self) -> int:
        return warehouses.check_connection(self.client)

    def list_warehouses(self) -> tuple[WarehouseRecord, ...]:
        return warehouses.list_warehouses(self.client)

    def get_stock(self, *, warehouse_code, external_sku=None, page=1, page_size=20, include_images=True) -> StockPage:
        return stock.get_stock(
            self.client, warehouse_code=warehouse_code, external_sku=external_sku, page=page,
            page_size=page_size, include_images=include_images,
        )

    def get_product_detail(self, *, external_sku) -> ProductDetail:
        return products.get_product_detail(self.client, external_sku)

    def read_stock_page(
        self, *, warehouse_code: str, external_skus: list[str],
        page: int = 1, page_size: int = MAX_STOCK_PAGE_SIZE,
    ) -> tuple[StockRecord, ...]:
        return stock.read_stock_page(
            self.client, warehouse_code=warehouse_code, external_skus=external_skus, page=page, page_size=page_size,
        )

    def read_warehouse_stock(self, *, warehouse_code: str) -> tuple[StockRecord, ...]:
        return stock.read_warehouse_stock(self.client, warehouse_code=warehouse_code)
