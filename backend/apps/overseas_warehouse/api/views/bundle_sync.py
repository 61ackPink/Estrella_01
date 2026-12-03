"""
-*- coding: utf-8 -*-
@File  : bundle_sync.py
@Author: 61ackPink
@Time  : 2026/12/03
@Desc  : 手动同步指定海外仓连接的组合关系
"""

import logging

from django.utils import timezone
from rest_framework import status

from apps.audit.services import build_audit_context
from apps.data_collectors.services.bundle_sync_service import SYNC_BUNDLES_ACTION, sync_bundle_history
from apps.overseas_warehouse.api.errors import connection_request_error_status
from apps.overseas_warehouse.api.views.connection import ConnectionView
from apps.overseas_warehouse.exceptions import ConnectionServiceError
from common.api.responses import CustomResponse


logger = logging.getLogger(__name__)
BUNDLE_SYNC_ERROR_STATUSES = {
    "web_account_not_configured": status.HTTP_400_BAD_REQUEST,
    "web_login_rejected": status.HTTP_400_BAD_REQUEST,
    "web_login_password_too_long": status.HTTP_400_BAD_REQUEST,
    "bundle_collector_unsupported": status.HTTP_400_BAD_REQUEST,
    "bundle_range_changed": status.HTTP_409_CONFLICT,
    "web_bundle_rate_limited": status.HTTP_429_TOO_MANY_REQUESTS,
    "web_login_rate_limited": status.HTTP_429_TOO_MANY_REQUESTS,
    "bundle_start_day_invalid": status.HTTP_503_SERVICE_UNAVAILABLE,
    "bundle_date_range_invalid": status.HTTP_503_SERVICE_UNAVAILABLE,
    "bundle_range_limit_invalid": status.HTTP_503_SERVICE_UNAVAILABLE,
    "web_bundle_timeout": status.HTTP_504_GATEWAY_TIMEOUT,
    "web_login_timeout": status.HTTP_504_GATEWAY_TIMEOUT,
}


class BundleSyncView(ConnectionView):
    """连接管理员可以手动同步当前账号的组合关系。"""

    permission_map = {"POST": "overseas_warehouse.manage_connections"}

    def post(self, request, connection_id):
        """
        从配置的起始日采集到当天，读完后保存组合和子件。

        Args:
            request: 请求体留空，日期和网页账号由后端读取。
            connection_id: 路径中的海外仓连接 ID。

        Returns:
            采集条数、日期段数、读取页数和入库结果。
        """
        audit_context = build_audit_context(request)
        if request.body:
            return self._fail(
                request, SYNC_BUNDLES_ACTION, connection_id, audit_context,
                "bundle_sync_body_not_allowed", "同步组合请不要提交请求体。",
            )

        try:
            result = sync_bundle_history(
                connection_id, end_date=timezone.localdate(), operator=request.user, audit_context=audit_context,
            )
        except ConnectionServiceError as error:
            response_status = BUNDLE_SYNC_ERROR_STATUSES.get(error.code) or connection_request_error_status(error.code)
            return self._fail(
                request, SYNC_BUNDLES_ACTION, connection_id, audit_context,
                error.code, str(error), response_status=response_status,
            )
        except Exception:
            # 底层异常可能带请求或网页凭据，只记录连接编号。
            logger.error("同步组合商品失败 connection_id=%s", connection_id)
            return self._fail(
                request, SYNC_BUNDLES_ACTION, connection_id, audit_context,
                "bundle_sync_failed", "组合同步失败，请稍后重试。",
                response_status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        return CustomResponse(data=result, message="组合同步成功。")
