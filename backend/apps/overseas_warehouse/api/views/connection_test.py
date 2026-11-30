"""
-*- coding: utf-8 -*-
@File  : connection_test.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 测试指定连接并返回安全结果
"""

import logging

from rest_framework import status

from apps.audit.models import OperationLog
from apps.audit.services import build_audit_context, create_operation_log
from apps.overseas_warehouse.api.views.connection import ConnectionView
from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.services.connection_test_service import test_saved_connection
from common.api.responses import CustomResponse


logger = logging.getLogger(__name__)
ERROR_STATUS = {
    "connection_not_found": status.HTTP_404_NOT_FOUND,
    "connection_inactive": status.HTTP_400_BAD_REQUEST,
    "connection_changed": status.HTTP_409_CONFLICT,
    "credential_key_invalid": status.HTTP_503_SERVICE_UNAVAILABLE,
    "credentials_unreadable": status.HTTP_503_SERVICE_UNAVAILABLE,
    "yc_timeout": status.HTTP_504_GATEWAY_TIMEOUT,
    "yc_rate_limited": status.HTTP_429_TOO_MANY_REQUESTS,
}


class ConnectionTestView(ConnectionView):
    """让授权管理员验证当前保存的元仓账号是否可用。"""

    permission_map = {"POST": "overseas_warehouse.manage_connections"}

    def post(self, request, connection_id):
        """按连接编号执行测试，浏览器只收到状态、时间或安全错误。"""
        audit_context = build_audit_context(request)
        # 测试必须读取已经保存的凭据，拒绝请求体，避免调用者误以为可以临时覆盖。
        if request.body:
            return self._test_failed(
                request, connection_id, audit_context, "connection_test_body_not_allowed",
                "测试连接只使用已保存的凭据，请不要提交请求体。", status.HTTP_400_BAD_REQUEST,
            )
        try:
            result = test_saved_connection(
                connection_id=connection_id, operator=request.user, audit_context=audit_context,
            )
        except ConnectionServiceError as exc:
            return self._test_failed(
                request, connection_id, audit_context, exc.code, str(exc),
                ERROR_STATUS.get(exc.code, status.HTTP_502_BAD_GATEWAY),
            )
        except Exception:
            # 底层网络或日志异常可能带请求信息，运行日志只记连接编号。
            logger.error("测试海外仓连接失败 connection_id=%s", connection_id)
            return self._test_failed(
                request, connection_id, audit_context, "connection_test_failed",
                "海外仓连接测试未完成，请稍后重试。", status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        return CustomResponse(data=result, message="连接测试成功。")

    def _test_failed(self, request, connection_id, audit_context, code, message, response_status):
        """记录测试失败的固定原因，日志异常时仍把原结果告诉前端。"""
        try:
            create_operation_log(
                operator=request.user, module="overseas_warehouse",
                action="overseas_warehouse_connections.test", action_name="测试海外仓连接",
                target_type=self.audit_target_type, target_id=connection_id,
                result=OperationLog.Result.FAILED, failure_code=code, failure_message=message,
                audit_context=audit_context,
            )
        except Exception:
            logger.warning("海外仓测试失败日志写入失败 connection_id=%s", connection_id)
        return CustomResponse(
            data={"code": code, "message": message}, message=message, status=response_status,
        )
