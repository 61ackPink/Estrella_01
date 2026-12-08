"""
-*- coding: utf-8 -*-
@File  : token_cache_config.py
@Author: 61ackPink
@Time : 2026/12/7 15:45
@Desc : token缓存配置
"""

# 首次拿到 Token 后，最多直接复用 12 小时。
TOKEN_REUSE_SECONDS = 12 * 60 * 60

# 缓存记录保留 24 小时，用于识别元仓重复返回的同一个 Token。
TOKEN_TRACKING_SECONDS = 24 * 60 * 60

TOKEN_CACHE_NAME = "integrations-yc-tokens"
TOKEN_CACHE_MAX_ENTRIES = 256
TOKEN_CACHE_LOCK_COUNT = 32
