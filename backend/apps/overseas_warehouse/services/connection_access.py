"""
-*- coding: utf-8 -*-
@File  : connection_access.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 给海外仓请求准备连接和凭据，并在请求后核对配置
"""

from hashlib import sha256

from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.models import OverseasWarehouseConnection
from apps.overseas_warehouse.providers.yc.adapter import YuanCangAdapter
from apps.overseas_warehouse.services.connection_service import read_credentials


def get_active_connection(connection_id):
    """按编号读取连接，找不到或已停用时直接报错。"""
    try:
        connection = OverseasWarehouseConnection.objects.get(pk=connection_id)
    except OverseasWarehouseConnection.DoesNotExist:
        raise ConnectionServiceError("connection_not_found", "海外仓连接不存在。") from None
    if not connection.is_active:
        raise ConnectionServiceError("connection_inactive", "请先启用这条海外仓连接。")
    return connection


def build_yuancang_adapter(connection):
    """用已保存的凭据创建元仓适配器，让同一连接的请求共用 Token。"""
    credentials = read_credentials(connection)
    # 换密会生成新密文。用它的摘要区分凭据版本，缓存标识里不用放明文。
    version = sha256(connection.credential_ciphertext.encode("ascii")).hexdigest()
    return YuanCangAdapter(credentials=credentials, cache_key=f"{connection.pk}:{version}")


def connection_is_current(connection):
    """确认请求期间连接没有被删除、停用或替换凭据。"""
    # 等元仓响应时不锁数据库。结果返回前再核对，避免把旧账号的数据交给页面。
    return OverseasWarehouseConnection.objects.filter(
        pk=connection.pk, is_active=True, credential_ciphertext=connection.credential_ciphertext,
    ).exists()
