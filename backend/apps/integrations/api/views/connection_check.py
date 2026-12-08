"""
-*- coding: utf-8 -*-
@File  : connection_check.py
@Author: 61ackPink
@Time  : 2026/12/8
@Desc  : 测试已保存的第三方连接并记录结果
"""

import logging

from rest_framework import status

from apps.audit.models import OperationLog
from apps.audit.services import build_audit_context, create_operation_log
from apps.integrations.services.connection_checks import (
    ConnectionCheckError,
    check_connection,
)
from apps.rbac.api.base import RBACAPIView
from common.api.responses import CustomResponse


logger = logging.getLogger(__name__)

TEST_ERRORS = {
    "connection_not_found": (status.HTTP_404_NOT_FOUND, "第三方连接不存在。"),
    "connection_inactive": (status.HTTP_400_BAD_REQUEST, "该第三方连接已停用。"),
    "connection_test_body_not_allowed": (
        status.HTTP_400_BAD_REQUEST, "测试连接使用已保存的凭据，请将请求体留空。",
    ),
    "connection_test_invalid_credentials": (
        status.HTTP_400_BAD_REQUEST, "已保存的连接凭据不完整。",
    ),
    "connection_test_unsupported_provider": (
        status.HTTP_400_BAD_REQUEST, "该服务商暂不支持测试连接。",
    ),
    "connection_test_credentials_rejected": (
        status.HTTP_400_BAD_REQUEST, "服务商拒绝了授权，请检查已保存的凭据。",
    ),
    "connection_test_crypto_unavailable": (
        status.HTTP_503_SERVICE_UNAVAILABLE, "暂时无法读取连接凭据，请联系管理员。",
    ),
    "connection_test_timeout": (status.HTTP_504_GATEWAY_TIMEOUT, "服务商授权请求超时。"),
    "connection_test_provider_failed": (
        status.HTTP_502_BAD_GATEWAY, "服务商暂时无法完成授权，请稍后重试。",
    ),
    "connection_test_changed": (
        status.HTTP_409_CONFLICT, "连接在测试期间已变更，请重新测试。",
    ),
    "connection_test_failed": (
        status.HTTP_500_INTERNAL_SERVER_ERROR, "连接测试未完成，请稍后重试。",
    ),
}


class ConnectionTestView(RBACAPIView):
    """验证已保存的连接凭据，并返回是否连通。"""

    permission_map = {"POST": "integrations.connection.test"}
    audit_target_type = "integration_connection"
    audit_target_kwarg = "connection_id"

    def post(self, request, connection_id: int):
        audit_context = build_audit_context(request)
        if request.body:
            return self._failed(
                request.user, connection_id, audit_context, "connection_test_body_not_allowed",
            )

        try:
            connection = check_connection(connection_id)
            self._record_test(
                request.user, connection_id, audit_context, target_name=connection.name,
            )
        except ConnectionCheckError as exc:
            return self._failed(request.user, connection_id, audit_context, exc.code)
        except Exception:
            logger.error("测试第三方连接失败，连接 ID=%s", connection_id)
            return self._failed(
                request.user, connection_id, audit_context, "connection_test_failed",
            )

        return CustomResponse(data={"connected": True}, message="连接测试成功。")

    def _record_test(
        self, operator, connection_id, audit_context, *, target_name="", failure_code="", failure_message="",
    ):
        """记录测试结果，只保存连接快照和固定失败原因。"""
        create_operation_log(
            operator=operator,
            module="integrations",
            action="integration_connections.test",
            action_name="测试第三方连接",
            target_type=self.audit_target_type,
            target_id=connection_id,
            target_name=target_name,
            result=OperationLog.Result.FAILED if failure_code else OperationLog.Result.SUCCESS,
            failure_code=failure_code,
            failure_message=failure_message,
            audit_context=audit_context,
        )

    def _failed(self, operator, connection_id, audit_context, code):
        if code not in TEST_ERRORS:
            code = "connection_test_failed"
        response_status, message = TEST_ERRORS[code]
        try:
            self._record_test(
                operator, connection_id, audit_context,
                failure_code=code, failure_message=message,
            )
        except Exception:
            logger.warning("第三方连接测试失败日志写入失败，连接 ID=%s", connection_id)
        return CustomResponse(data={"code": code}, message=message, status=response_status)
