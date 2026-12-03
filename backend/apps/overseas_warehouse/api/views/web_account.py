"""
-*- coding: utf-8 -*-
@File  : web_account.py
@Author: 61ackPink
@Time  : 2026/12/02
@Desc  : 为指定海外仓连接保存网页采集账号
"""

import logging

from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import ParseError, UnsupportedMediaType

from apps.audit.services import build_audit_context, create_operation_log
from apps.data_collectors.services.web_account_service import save_web_account, test_web_account
from apps.overseas_warehouse.api.errors import connection_request_error_status
from apps.overseas_warehouse.api.serializers.web_account import WebAccountSerializer
from apps.overseas_warehouse.api.views.connection import ACTION_NAMES, ConnectionView
from apps.overseas_warehouse.exceptions import ConnectionServiceError
from common.api.responses import CustomResponse


logger = logging.getLogger(__name__)
SAVE_WEB_ACCOUNT = "save_web_account"
TEST_WEB_ACCOUNT = "test_web_account"
WEB_TEST_ERROR_STATUSES = {
    "web_account_not_configured": status.HTTP_400_BAD_REQUEST,
    "web_login_provider_unsupported": status.HTTP_400_BAD_REQUEST,
    "web_login_password_too_long": status.HTTP_400_BAD_REQUEST,
    "web_login_rejected": status.HTTP_400_BAD_REQUEST,
    "web_login_rate_limited": status.HTTP_429_TOO_MANY_REQUESTS,
    "web_login_timeout": status.HTTP_504_GATEWAY_TIMEOUT,
}


class ConnectionWebAccountView(ConnectionView):
    """只有连接管理员可以保存该连接的网页采集账号。"""

    permission_map = {"PUT": "overseas_warehouse.manage_connections"}

    def put(self, request, connection_id):
        """
        校验完整的一套网页账号，按连接加密保存。

        Args:
            request: JSON 请求体里的网页用户名和密码。
            connection_id: 路径中的海外仓连接 ID。

        Returns:
            网页账号配置状态和配置时间，失败时返回统一错误。
        """
        audit_context = build_audit_context(request)
        try:
            serializer = WebAccountSerializer(data=request.data)
        except ParseError:
            return self._fail(
                request, SAVE_WEB_ACCOUNT, connection_id, audit_context,
                "web_account_invalid_json", "请求内容格式不正确。",
            )
        except UnsupportedMediaType:
            return self._fail(
                request, SAVE_WEB_ACCOUNT, connection_id, audit_context,
                "web_account_unsupported_media", "请求内容须使用 JSON。",
                response_status=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            )
        if not serializer.is_valid():
            return self._fail(
                request, SAVE_WEB_ACCOUNT, connection_id, audit_context,
                "web_account_invalid_input", "网页采集账号校验失败。", errors=serializer.errors,
            )

        try:
            # 凭据与成功日志一起保存。日志失败时回滚，页面可以安全重试。
            with transaction.atomic():
                configured_at = save_web_account(connection_id, **serializer.validated_data)
                create_operation_log(
                    operator=request.user, module="overseas_warehouse",
                    action=f"overseas_warehouse_connections.{SAVE_WEB_ACCOUNT}",
                    action_name=ACTION_NAMES[SAVE_WEB_ACCOUNT], target_type=self.audit_target_type,
                    target_id=connection_id, changes={"web_account_configured": True}, audit_context=audit_context,
                )
        except ConnectionServiceError as error:
            response_status = (
                status.HTTP_400_BAD_REQUEST if error.code == "web_account_required"
                else connection_request_error_status(error.code)
            )
            return self._fail(
                request, SAVE_WEB_ACCOUNT, connection_id, audit_context,
                error.code, str(error), response_status=response_status,
            )
        except Exception:
            # 底层异常可能带请求内容或数据库参数，运行日志只记连接编号。
            logger.error("保存网页采集账号失败 connection_id=%s", connection_id)
            return self._fail(
                request, SAVE_WEB_ACCOUNT, connection_id, audit_context,
                "web_account_save_failed", "网页采集账号保存失败。",
                response_status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        return CustomResponse(
            data={"web_account_configured": True, "configured_at": timezone.localtime(configured_at).isoformat()},
            message="网页采集账号已保存。",
        )


class ConnectionWebAccountTestView(ConnectionView):
    """让连接管理员测试已保存的网页采集账号。"""

    permission_map = {"POST": "overseas_warehouse.manage_connections"}

    def post(self, request, connection_id):
        """
        调用网页登录检查已保存的账号是否可用。

        Args:
            request: 请求体应留空。
            connection_id: 路径中的海外仓连接 ID。

        Returns:
            登录结果和测试时间，失败时返回可读提示。
        """
        audit_context = build_audit_context(request)
        # 测试只使用已保存的网页账号，避免临时输入覆盖正在测试的配置。
        if request.body:
            return self._fail(
                request, TEST_WEB_ACCOUNT, connection_id, audit_context,
                "web_account_test_body_not_allowed", "网页登录测试请不要提交请求体。",
            )

        try:
            result = test_web_account(
                connection_id=connection_id, operator=request.user, audit_context=audit_context,
            )
        except ConnectionServiceError as error:
            response_status = WEB_TEST_ERROR_STATUSES.get(error.code) or connection_request_error_status(error.code)
            return self._fail(
                request, TEST_WEB_ACCOUNT, connection_id, audit_context,
                error.code, str(error), response_status=response_status,
            )
        except Exception:
            logger.error("测试网页采集账号失败 connection_id=%s", connection_id)
            return self._fail(
                request, TEST_WEB_ACCOUNT, connection_id, audit_context,
                "web_account_test_failed", "网页采集账号测试未完成，请稍后再试。",
                response_status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        return CustomResponse(data=result, message="网页采集账号测试成功。")
