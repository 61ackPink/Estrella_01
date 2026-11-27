"""
-*- coding: utf-8 -*-
@File  : stock_scope.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 刷新和读取库存时使用同一套范围判断
"""

import json
from hashlib import sha256


def stock_scope_fingerprint(source, account):
    """账号、仓库或站点改了，就不能再用之前的库存。"""
    identity = [
        account, source.connection_id, source.warehouse_code, source.site_id,
        source.external_site_code,
    ]
    return sha256(json.dumps(identity).encode()).hexdigest()
