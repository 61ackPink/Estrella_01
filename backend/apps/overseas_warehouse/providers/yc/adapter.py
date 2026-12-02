"""
-*- coding: utf-8 -*-
@File  : adapter.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 对外提供元仓连接测试、查仓、查库存和查商品资料
"""

from apps.overseas_warehouse.providers.yc.api.client import YuanCangClient
from apps.overseas_warehouse.providers.yc.api.endpoints import CUSTOMER_WAREHOUSES_PATH, STOCK_PATH
from apps.overseas_warehouse.providers.yc.services import products
from apps.overseas_warehouse.providers.yc.services.stock import normalize_stock_page
from apps.overseas_warehouse.providers.yc.services.warehouses import build_warehouse_list


class YuanCangAdapter:
    """接收已经读取的凭据，由元仓客户端完成 HTTP 请求。"""

    def __init__(self, *, credentials, cache_key):
        """用当前凭据和缓存标识创建客户端，不需要访问数据库。"""
        self._client = YuanCangClient(credentials, cache_key)

    def verify_authorization(self):
        """向元仓重新申请 Token，确认当前凭据能通过授权。"""
        # 手动测试要验证这一次的凭据。直接使用缓存会把上一次授权成功当成当前结果。
        self._client.authorize(verify_credentials=True)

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

    def fetch_product_detail(self, customer_sku):
        """用当前账号按客户 SKU 查 ERP 商品详情。"""
        return products.fetch_product_detail(self._client, customer_sku)
