"""
-*- coding: utf-8 -*-
@File  : error.py
@Author: 61ackPink
@Time : 2026/12/9 11:42
@Desc : 异常配置
"""


# ==================== 仓库查询异常配置 ====================
class WarehouseQueryError(Exception):
    """服务商查仓失败，供调用方区分超时和其他上游错误。"""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


# ==================== 库存查询异常配置 ====================
class StockQueryError(Exception):
    """服务商库存查询失败，供调用方区分失败原因。"""

    _PROVIDER_ERROR_CODES = {
        "yc_timeout": "stock_query_timeout",
        "yc_page_total_changed": "stock_total_changed",
    }

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code

    @classmethod
    def from_provider_code(cls, code: str) -> "StockQueryError":
        """将服务商错误码转换为统一的库存查询异常。"""
        return cls(cls._PROVIDER_ERROR_CODES.get(code, "stock_query_failed"))


# ==================== 商品查询异常配置 ====================
class ProductQueryError(Exception):
    """商品列表查询失败。"""

    _PROVIDER_ERROR_CODES = {
        "yc_timeout": "product_query_timeout",
        "yc_page_total_changed": "product_total_changed",
    }

    _MESSAGES = {
        "product_query_timeout": "查询商品列表超时，请稍后重试。",
        "product_total_changed": "读取期间商品总数已变化，请重新查询。",
        "product_query_failed": "商品列表查询失败，请稍后重试。",
    }

    def __init__(self, code: str):
        self.code = code
        super().__init__(self._MESSAGES.get(code, self._MESSAGES["product_query_failed"]))

    @classmethod
    def from_provider_code(cls, code: str) -> "ProductQueryError":
        return cls(cls._PROVIDER_ERROR_CODES.get(code, "product_query_failed"))


# ==================== 组合查询异常配置 ====================
class BundleQueryError(Exception):
    """服务商组合查询失败，供调用方区分失败原因。"""

    _PROVIDER_ERROR_CODES = {
        "yc_timeout": "bundle_query_timeout",
        "yc_page_total_changed": "bundle_total_changed",
        "yc_web_login_rate_limited": "bundle_query_rate_limited",
        "yc_web_bundle_rate_limited": "bundle_query_rate_limited",
        "yc_web_login_rejected": "bundle_login_rejected",
    }

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code

    @classmethod
    def from_provider_code(cls, code: str) -> "BundleQueryError":
        """将服务商错误码转换为统一的组合查询异常。"""
        return cls(cls._PROVIDER_ERROR_CODES.get(code, "bundle_query_failed"))
