"""
-*- coding: utf-8 -*-
@File  : connection_checks.py
@Author: 61ackPink
@Time  : 2026/12/8
@Desc  : 读取已保存的第三方连接并测试凭据
"""

from django.core.exceptions import ValidationError

from apps.integrations.models import IntegrationConnection
from apps.integrations.services.connections import load_connection_access
from apps.integrations.services.credential_crypto import CredentialCryptoError
from apps.integrations.warehouse.yc.api.auth import (
    verify_credentials as verify_yc_credentials,
)
from apps.integrations.warehouse.yc.common.http import YcRequestsError


class ConnectionCheckError(Exception):
    """测试连接时可安全交给接口层的业务错误。"""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _check_yc_credentials(credentials: dict) -> None:
    """把元仓授权失败转换成测试连接用的统一错误编码。"""
    try:
        verify_yc_credentials(credentials)
    except ValidationError:
        raise ConnectionCheckError("connection_test_invalid_credentials") from None
    except YcRequestsError as exc:
        if exc.code == "yc_timeout":
            raise ConnectionCheckError("connection_test_timeout") from None
        if exc.http_status in (400, 401, 403, 422) or exc.provider_state in (
            "000400", "000401", "000403", "000422",
        ):
            raise ConnectionCheckError("connection_test_credentials_rejected") from None
        raise ConnectionCheckError("connection_test_provider_failed") from None


CONNECTION_CHECKERS = {
    IntegrationConnection.Provider.YC: _check_yc_credentials,
}


def check_connection(connection_id: int) -> IntegrationConnection:
    """按连接 ID 验证已保存的凭据，成功后返回连接对象。"""
    try:
        connection, credentials, _ = load_connection_access(connection_id)
    except ValidationError as exc:
        # 连接不存在或已停用。
        connection_errors = getattr(exc, "error_dict", {}).get("connection_id", [])

        if connection_errors:
            raise ConnectionCheckError(connection_errors[0].code) from None

        # 凭据缺失或格式不正确。
        raise ConnectionCheckError("connection_test_invalid_credentials") from None
    except CredentialCryptoError:
        raise ConnectionCheckError("connection_test_crypto_unavailable") from None

    checker = CONNECTION_CHECKERS.get(connection.provider_code)
    if checker is None:
        raise ConnectionCheckError("connection_test_unsupported_provider")

    checker(credentials)
    # 等待服务商响应期间，连接可能已经换密、停用或被删除。
    if not IntegrationConnection.objects.filter(
        pk=connection.pk,
        is_active=True,
        credential_ciphertext=connection.credential_ciphertext,
    ).exists():
        raise ConnectionCheckError("connection_test_changed")

    return connection
