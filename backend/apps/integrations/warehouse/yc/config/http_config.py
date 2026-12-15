"""
-*- coding: utf-8 -*-
@File  : http_config.py
@Author: 61ackPink
@Time : 2026/12/7 11:56
@Desc : 
"""

# 建立连接和等待响应数据的超时均设为 5 秒。
REQUEST_TIMEOUT_SECONDS = 5

# 单次响应正文最多读取 1 MiB，超出时结束读取并报错。
MAX_RESPONSE_BYTES = 1024 * 1024

# 元仓响应中 state 字段的业务成功值。
SUCCESS_STATE = "000001"

# 请求数据，一页最大数量
MAX_PAGE_SIZE = 100

# 请求数据，最大天数
MAX_RANGE_DAYS = 90

# 并发配置
CONCURRENT_WORKERS = {
    # 单次整仓查询的后续分页并发数，设为 1 时逐页读取。
    "stock_page": 4,
    # 商品列表只在缓存未命中时读取。
    "product_page": 3
}