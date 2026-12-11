"""
-*- coding: utf-8 -*-
@File  : web_config.py.py
@Author: 61ackPink
@Time : 2026/12/11 21:26
@Desc : 
"""

# ================== 元仓网页加密配置 ==================

# 元仓网页 RSA 公钥，用于登录密码加密及请求签名。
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

# ================== 元仓网页公共配置 ==================

# 模拟网页登录时使用的设备名称。
DEVICE_NAME = "Chrome"

# ================== 元仓网页请求头配置 ==================

WEB_HEADERS = {
    "Accept": "*/*",                    # 接受的响应内容类型
    "Content-Type": "application/json", # 请求体数据格式
    "group": "rpc-service-group-test",  # 元仓服务分组
    "paramtype": "1",                   # 元仓参数类型标识
    "prefix": "com.yuancang",           # 元仓服务前缀
    "version": "undefined",             # 元仓版本参数
}

# 登录前尚未获取 Web Token，沿用元仓网页的默认授权头。
LOGIN_AUTHORIZATION = "Bearer undefined"
