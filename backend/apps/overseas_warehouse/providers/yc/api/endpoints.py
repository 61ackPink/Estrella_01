"""
-*- coding: utf-8 -*-
@File  : endpoints.py
@Author: 61ackPink
@Time  : 2026/11/29
@Desc  : 元仓接口地址和请求参数
"""

from ..config import PRODUCT_IMAGE_PAGE_SIZE, PRODUCT_IMAGE_TIMEOUT


LOGIN_PATH = "/api/openPlatform/authorization/login"
WAREHOUSE_PATH = "/api/openPlatform/baseData/customerWarehouse"
STOCK_PATH = "/api/openPlatform/stock/list"
PRODUCT_LIST_PATH = "/api/openPlatform/product/list"
PRODUCT_DETAIL_PATH = "/api/openPlatform/product/detail"


def request_warehouses(client, *, verify_credentials=False):
    return client.post_authenticated(WAREHOUSE_PATH, {}, verify_credentials=verify_credentials)


def request_stock(client, *, warehouse_code, page, page_size, external_sku=None):
    params = {"warehouseCode": warehouse_code, "page": page, "prePage": page_size}
    if external_sku is not None:
        # 页面只查一个 SKU，元仓的库存接口仍要求传数组。
        params["customerSku"] = [external_sku]
    return client.post_authenticated(STOCK_PATH, params)


def request_product_list(client, *, sku=None):
    params = {"page": 1, "prePage": PRODUCT_IMAGE_PAGE_SIZE}
    if sku is not None:
        params["customerSku"] = sku
    return client.post_authenticated(PRODUCT_LIST_PATH, params, timeout=PRODUCT_IMAGE_TIMEOUT)


def request_product_detail(client, sku):
    return client.post_authenticated(PRODUCT_DETAIL_PATH, {"customerSku": sku})
