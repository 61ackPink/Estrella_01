"""
-*- coding: utf-8 -*-
@File  : url_config.py
@Author: 61ackPink
@Time : 2026/12/5 13:34
@Desc : url相关配置
"""

pub_config = {
    "base_url": {
        "url": "https://api.yc-client.anestcang.com",
        "description": "元仓接口根地址"
    }
}

api_config = {
    "login": {
        "url": pub_config["base_url"]["url"] + "/api/openPlatform/authorization/login",
        "description": "授权"
    }
}