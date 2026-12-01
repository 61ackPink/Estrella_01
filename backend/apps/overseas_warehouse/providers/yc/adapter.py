"""
-*- coding: utf-8 -*-
@File  : adapter.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 对外提供元仓连接测试、查仓、查库存和查商品图片
"""

from dataclasses import dataclass
from time import perf_counter

from apps.overseas_warehouse.providers.yc.api.client import YuanCangClient
from apps.overseas_warehouse.providers.yc.api.endpoints import CUSTOMER_WAREHOUSES_PATH, STOCK_PATH
from apps.overseas_warehouse.providers.yc.services import products
from apps.overseas_warehouse.providers.yc.services.connection import validate_customer_warehouses
from apps.overseas_warehouse.providers.yc.services.stock import normalize_stock_page
from apps.overseas_warehouse.providers.yc.services.warehouses import build_warehouse_list


@dataclass(frozen=True)
class ConnectionTimings:
    """只保留两次请求的耗时，方便联调时区分慢在哪一步。"""

    authorization_ms: int
    warehouse_ms: int


class YuanCangAdapter:
    """接收已经读取的凭据，由元仓客户端完成 HTTP 请求。"""

    def __init__(self, *, credentials, cache_key):
        """用当前凭据和缓存标识创建客户端，不需要访问数据库。"""
        self._client = YuanCangClient(credentials, cache_key)

    def test_connection(self):
        """重新授权，再读取客户仓库。两步都成功后返回分段耗时。"""
        start = perf_counter()
        token = self._client.authorize(verify_credentials=True)
        authorized = perf_counter()
        response = self._client.post_authenticated(CUSTOMER_WAREHOUSES_PATH, {}, token=token)
        validate_customer_warehouses(response)
        return ConnectionTimings(
            authorization_ms=round((authorized - start) * 1000),
            warehouse_ms=round((perf_counter() - authorized) * 1000),
        )

    def list_warehouses(self):
        """读取当前元仓账号开通的仓库，查询时优先用已有 Token。"""
        response = self._client.post_authenticated(CUSTOMER_WAREHOUSES_PATH, {})
        return build_warehouse_list(response)

    def fetch_stock_page(self, *, warehouse_code, site_code, page, page_size):
        """按元仓分页规则读取一页库存，再核对响应属于当前仓库。"""
        response = self._client.post_authenticated(STOCK_PATH, {
            "warehouseCode": warehouse_code, "page": page, "prePage": page_size,
        })
        return normalize_stock_page(
            response, warehouse_code=warehouse_code, site_code=site_code, page=page, page_size=page_size,
        )

    def fetch_product_images_by_sku(self, skus):
        """用当前连接的客户端查商品图片，沿用相同的账号和 Token。"""
        return products.fetch_product_images_by_sku(self._client, skus)
