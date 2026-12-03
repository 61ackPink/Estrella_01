"""
-*- coding: utf-8 -*-
@File  : errors.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 整理海外仓外部查询的 HTTP 错误状态
"""

from rest_framework import status


def connection_request_error_status(code):
    """让测试连接和读取仓库对同一种失败返回相同的 HTTP 状态。"""
    return {
        "connection_not_found": status.HTTP_404_NOT_FOUND,
        "connection_inactive": status.HTTP_400_BAD_REQUEST,
        "connection_changed": status.HTTP_409_CONFLICT,
        "warehouse_sync_conflict": status.HTTP_409_CONFLICT,
        "warehouse_catalog_not_synced": status.HTTP_409_CONFLICT,
        "credential_key_invalid": status.HTTP_503_SERVICE_UNAVAILABLE,
        "credentials_unreadable": status.HTTP_503_SERVICE_UNAVAILABLE,
        "yc_timeout": status.HTTP_504_GATEWAY_TIMEOUT,
        "yc_rate_limited": status.HTTP_429_TOO_MANY_REQUESTS,
    }.get(code, status.HTTP_502_BAD_GATEWAY)
