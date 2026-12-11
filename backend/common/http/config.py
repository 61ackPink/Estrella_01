"""
-*- coding: utf-8 -*-
@File  : config.py
@Author: 61ackPink
@Time : 2026/12/11 16:23
@Desc : HTTP 公共配置
"""

# ================== HTTP 连接池配置 ==================

pool_config = {
    # 最多保留多少个不同目标的连接池。
    "pool_connections": 10,

    # 每个连接池最多保留多少条可复用的连接。
    "pool_maxsize": 10,

    # 连接池繁忙时是否阻塞等待。
    # False 表示允许临时创建额外连接，避免请求一直等待。
    "pool_block": False,

    # 请求失败时不自动重试，避免重复提交业务数据。
    "max_retries": 0,
}
