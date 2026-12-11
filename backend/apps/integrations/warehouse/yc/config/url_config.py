"""
-*- coding: utf-8 -*-
@File  : url_config.py
@Author: 61ackPink
@Time : 2026/12/5 13:34
@Desc : url相关配置
"""

pub_config = {
    "api_base_url": {
        "url": "https://api.yc-client.anestcang.com",
        "description": "元仓接口根地址"
    },
    "web_base_url": {
        "url": "https://yc-client.anestcang.com",
        "description": "元仓网页根地址"
    }
}

api_config = {
    "login": {
        "url": pub_config["api_base_url"]["url"] + "/api/openPlatform/authorization/login",
        "description": "授权"
    },
    "customer_warehouses": {
        "url": pub_config["api_base_url"]["url"] + "/api/openPlatform/baseData/customerWarehouse",
        "description": "查询当前元仓账号开通的仓库"
    },
    "stock_list": {
        "url": pub_config["api_base_url"]["url"] + "/api/openPlatform/stock/list",
        "description": "查询指定仓库的库存分页"
    },
    "product_list": {
        "url": pub_config["api_base_url"]["url"] + "/api/openPlatform/product/list",
        "description": "查询指定仓库的商品列表"
    }
    # "product_detail": {
    #     "url": pub_config["api_base_url"]["url"] + "/api/openPlatform/product/detail",
    #     "description": "根据商品 SKU 查询元仓商品详情"
    # }
}

web_config = {
    "login": {
        "url": pub_config["web_base_url"]["url"] + "/api/user/authorization/login",
        "description": "登录"
    },
    "bundle_list": {
        "url": pub_config["web_base_url"]["url"] + "/api/product/productMap/list",
        "description": "商品组合列表"
    }
}
