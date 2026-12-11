"""
-*- coding: utf-8 -*-
@File  : credential_config.py
@Author: 61ackPink
@Time : 2026/12/11 17:11
@Desc : 第三方数据集成公共配置
"""

# ================== 第三方连接凭据配置 ==================
#
# required：是否必须配置该授权方式。
# fields：该授权方式需要提供的凭据字段及显示名称。
#
# 选填的授权方式可以不提交，一旦提交则必须填写完整。
# 此处仅定义凭据规则，禁止填写实际账号、密码和密钥。

provider = {
    # 元仓
    "yc": {

        # 开放 API 授权
        "api": {
            "required": True,
            "fields": {
                "app_key": "App Key",
                "app_secret": "App Secret",
            },
        },

        # 网页登录授权
        "web": {
            "required": False,
            "fields": {
                "username": "登录账号",
                "password": "登录密码",
            },
        },
    },
}