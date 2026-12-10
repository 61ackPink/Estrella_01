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
        "yc_stock_total_changed": "stock_total_changed",
    }

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code

    @classmethod
    def from_provider_code(cls, code: str) -> "StockQueryError":
        """将服务商错误码转换为统一的库存查询异常。"""
        return cls(cls._PROVIDER_ERROR_CODES.get(code, "stock_query_failed"))
