"""
-*- coding: utf-8 -*-
@File  : config.py
@Author: 61ackPink
@Time  : 2026/12/02
@Desc  : 保存元仓网页登录的固定地址和请求设置
"""

# 登录和采集都用这里的固定元仓地址，调用方不会传入请求目的地。
config = {
    "login_config": {
        "url": "https://yc-client.anestcang.com/api/user/authorization/login",
    },
    "bundle_config": {
        "url": "https://yc-client.anestcang.com/api/product/productMap/list",
        # 首次同步从这天开始，后续重扫也要覆盖这个日期。
        "start_day": "2026-09-10",
        "max_data_range_days": 90,
    },
    "public_config": {
        "request_timeout_seconds": 15,
        "max_response_bytes": 1024 * 1024,
        "device_name": "Chrome",
    },
}


LOGIN_HEADERS = {
    "Accept": "*/*",
    "Content-Type": "application/json",
    "Authorization": "Bearer undefined",
    "group": "rpc-service-group-test",
    "paramtype": "1",
    "prefix": "com.yuancang",
    "version": "undefined",
}

# 元仓网页用于登录请求的公开密钥。网页账号和密码仍从数据库密文读取。
LOGIN_PUBLIC_KEY = b"""-----BEGIN PUBLIC KEY-----
MIICIjANBgkqhkiG9w0BAQEFAAOCAg8AMIICCgKCAgEA1MlgWuWiqOEMYUPkrR+B
JBDI6TiReZz4vQ0q9Y81d7LNK7vfmu8cGfwuvAw9aWjV6dW1ru0veHXMWwkgbd8W
x2pZSaC9mj4kolcYDV6NpnGYZD1bp4kmTQi0mdnuF5Zd06hLUrznewX8sb2tUfVH
ziAmdcNicYdRl3WQWiMWXNQL8kp9OpnD1+N22GPaIGC3hk9SIxHSbzQAoetTGBsx
qD/iDwicw49Ec1KMUzvMzVaf1i2K/1icCHxZp0RelMprbhvxcv9s3S0eyrTilRlc
oPU75U3cAeCp+hid2CG64Onz0Xu1P4pc5K/AOt64y2fcWED4sv1rcWto9s92ocI3
Mh/9w0Tk1Mn1wqgZgZnh8/AvAJKQcs/FvPQ3082nz/UGn/JWpibeASCBbfGxlwGh
2CZyVOtR4NNDwqn0Ysq/FvLdyiKMjHL01iEHHgtupHXgY9Qlro3apF5JiHU5jZN4
MW2odM2TyvSMP+rssQIeU2E7pZ+uGCQsOD5MvSQ46k+cHTgk69eS5SghEKfM1j9T
+wsesVNFRQCTgAh283JD0nzMThYPWJeiavei7pE3oVyq4g/0aWMZmm15IlV57w2d
IBkwZp5oqQVOaUkBQJfYxGTtykMV+7gnc2PNnxGCoUQyqU/ICcbWmvZWxCVNX+YM
dWxVDPljqwSNc6jH3RqNfpMCAwEAAQ==
-----END PUBLIC KEY-----"""
