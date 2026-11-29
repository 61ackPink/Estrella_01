"""
-*- coding: utf-8 -*-
@File  : config.py
@Author: 61ackPink
@Time  : 2026/11/28
@Desc  : 读取元仓账号配置及仓库查询开关
"""

import json
import os
from dataclasses import dataclass
from urllib.parse import urlsplit

from django.utils.crypto import salted_hmac

from apps.overseas_warehouse.providers.contracts.errors import ERPConnectionError


REQUEST_TIMEOUT = 15
MAX_RESPONSE_BYTES = 1024 * 1024
LOGIN_CACHE_SECONDS = 60 * 60
# 补图只看一页目录。等不到图片时，可以先把库存交还给页面。
PRODUCT_IMAGE_PAGE_SIZE = 100
PRODUCT_IMAGE_TIMEOUT = 3
PRODUCT_IMAGE_CACHE_SECONDS = 5 * 60


@dataclass(frozen=True, repr=False)
class YuanCangConfig:
    base_url: str
    app_key: str
    app_secret: str

    @property
    def account_fingerprint(self):
        # 标记算法沿用原来的写法，拆分代码后已有快照仍能按原账号查到。
        identity = json.dumps([self.base_url, self.app_key, self.app_secret])
        return salted_hmac("inventory.yuancang.account", identity, algorithm="sha256").hexdigest()


def load_config(credential_profile):
    # default 沿用原来的变量名。其他账号各自使用带配置名称的一组变量。
    prefix = "YUANCANG" if credential_profile == "default" else f"YUANCANG_{credential_profile.upper()}"
    base_url = os.getenv(f"{prefix}_API_BASE_URL", "").strip().rstrip("/")
    app_key = os.getenv(f"{prefix}_APP_KEY", "").strip()
    app_secret = os.getenv(f"{prefix}_APP_SECRET", "").strip()

    try:
        url = urlsplit(base_url)
        valid_url = (
            url.scheme == "https" and url.hostname
            and (url.port is None or 1 <= url.port <= 65535)
            and url.username is None and url.password is None
            and not (url.query or url.fragment)
        )
    except ValueError:
        valid_url = False
    if not valid_url or not app_key or not app_secret:
        raise ERPConnectionError(
            "erp_configuration_missing", "元仓部署配置缺失或地址无效，请检查对应环境变量。",
            status_code=503,
        )
    return YuanCangConfig(base_url, app_key, app_secret)


def warehouse_query_enabled():
    # 老环境只配了旧开关。新开关留空时，先用原配置继续查实时库存。
    value = os.getenv("YUANCANG_ENABLE_WAREHOUSE_QUERY", "").strip()
    if not value:
        value = os.getenv("YUANCANG_ENABLE_WAREHOUSE_REFRESH", "").strip()
    return value.lower() == "true"
