"""
-*- coding: utf-8 -*-
@File  : connection_access.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 读取海外仓连接，按服务商创建适配器，并核对连接是否变更
"""

from hashlib import sha256

from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.models import OverseasWarehouseConnection
from apps.overseas_warehouse.providers.yc.adapter import YuanCangAdapter
from apps.overseas_warehouse.services.connection_service import read_credentials


_PROVIDER_ADAPTERS = {
    OverseasWarehouseConnection.Provider.YUANCANG: YuanCangAdapter,
}


def get_active_connection(connection_id, *, for_update=False):
    """读取启用连接，保存配置时可以在事务里锁住它。"""
    connections = (
        OverseasWarehouseConnection.objects.select_for_update() if for_update else OverseasWarehouseConnection.objects
    )
    try:
        connection = connections.get(pk=connection_id)
    except OverseasWarehouseConnection.DoesNotExist:
        raise ConnectionServiceError("connection_not_found", "海外仓连接不存在。") from None
    if not connection.is_active:
        raise ConnectionServiceError("connection_inactive", "请先启用这条海外仓连接。")
    return connection


def build_provider_adapter(connection):
    """按连接上保存的服务商编码，用这条连接的凭据创建适配器。"""
    adapter_class = _PROVIDER_ADAPTERS.get(connection.provider_code)
    if adapter_class is None:
        # 调用方只传连接，由这里认服务商。未知编码不尝试读取凭据。
        raise ConnectionServiceError("provider_unsupported", "该海外仓服务商暂不支持读取凭据。")

    credentials = read_credentials(connection)
    return adapter_class(credentials=credentials, cache_key=connection_cache_key(connection))


def connection_cache_key(connection):
    """为同一条连接当前的凭据生成缓存标识，标识里只用密文的摘要。"""
    # 按连接和凭据版本区分 Token。换密或换账号时用新标识，避免继续用旧账号的授权。
    version = sha256(connection.credential_ciphertext.encode("ascii")).hexdigest()
    return f"{connection.pk}:{version}"


def connection_is_current(connection, *, check_warehouse_catalog=False):
    """确认连接和凭据仍然有效，使用本地仓库清单的请求还会核对同步时间。"""
    # 等元仓响应时不锁数据库。结果返回前再核对，避免把旧账号的数据交给页面。
    current = OverseasWarehouseConnection.objects.filter(
        pk=connection.pk, is_active=True, credential_ciphertext=connection.credential_ciphertext,
    )
    if check_warehouse_catalog:
        current = current.filter(warehouses_synced_at=connection.warehouses_synced_at)
    return current.exists()
