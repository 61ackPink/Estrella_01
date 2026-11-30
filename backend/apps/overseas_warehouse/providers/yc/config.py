"""
-*- coding: utf-8 -*-
@File  : config.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 管理元仓地址、请求限制与授权缓存设置
"""

# 固定使用元仓正式地址。页面不能指定目的地，避免把账号凭据发给别的网站。
BASE_URL = "https://api.yc-client.anestcang.com"
REQUEST_TIMEOUT_SECONDS = 5
MAX_RESPONSE_BYTES = 1024 * 1024
TOKEN_REUSE_SECONDS = 12 * 60 * 60
# 多留一段记录以识别元仓返回的旧 Token，实际复用仍受 12 小时限制。
TOKEN_TRACKING_SECONDS = 24 * 60 * 60
