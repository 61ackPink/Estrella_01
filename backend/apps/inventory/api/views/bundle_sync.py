"""
-*- coding: utf-8 -*-
@File  : bundle_sync.py
@Author: 61ackPink
@Time : 2026/12/12 18:00
@Desc : 接收组合关系同步请求，返回采集和入库统计
"""

import logging
from datetime import date

from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils import timezone
from rest_framework import status

from apps.audit.models import OperationLog
from apps.audit.services import build_audit_context, create_operation_log
from apps.integrations.services.credential_crypto import CredentialCryptoError
from apps.integrations.warehouse.error import BundleQueryError
from apps.inventory.services.bundle_sync_service import BundleSyncConflictError, sync_bundles
from apps.rbac.api.base import RBACAPIView
from common.api.responses import CustomResponse


logger = logging.getLogger(__name__)

# 沿用旧版组合采集的起始日期，每次同步到当天。
BUNDLE_SYNC_START_DATE = date(2026, 9, 10)

# 接口错误响应和失败操作日志共用同一套提示。
BUNDLE_SYNC_ERRORS = {
    "bundle_sync_invalid_mode": (
        status.HTTP_400_BAD_REQUEST, "同步方式 sync_mode 只能指定一次，取值为 incremental 或 full。",
    ),
    "bundle_sync_body_not_allowed": (
        status.HTTP_400_BAD_REQUEST, "同步组合使用已保存的连接，请将请求体留空。",
    ),
    "connection_not_found": (
        status.HTTP_404_NOT_FOUND, "第三方连接不存在。",
    ),
    "connection_inactive": (
        status.HTTP_400_BAD_REQUEST, "该第三方连接已停用。",
    ),
    "bundle_sync_invalid_connection": (
        status.HTTP_400_BAD_REQUEST, "请检查该服务商是否支持组合查询，以及网页凭据是否已配置完整。",
    ),
    "bundle_sync_conflict": (
        status.HTTP_409_CONFLICT, "采集期间连接或组合数据已变更，请重新同步。",
    ),
    "bundle_sync_crypto_unavailable": (
        status.HTTP_503_SERVICE_UNAVAILABLE, "暂时无法读取连接凭据，请联系管理员。",
    ),
    "bundle_query_timeout": (
        status.HTTP_504_GATEWAY_TIMEOUT, "查询服务商组合超时，请稍后重试。",
    ),
    "bundle_total_changed": (
        status.HTTP_409_CONFLICT, "采集期间服务商的组合总数发生变化，请重新同步。",
    ),
    "bundle_query_rate_limited": (
        status.HTTP_429_TOO_MANY_REQUESTS, "服务商限制了请求频率，请稍后重试。",
    ),
    "bundle_login_rejected": (
        status.HTTP_400_BAD_REQUEST, "服务商拒绝了网页登录，请检查已保存的网页凭据。",
    ),
    "bundle_query_failed": (
        status.HTTP_502_BAD_GATEWAY, "暂时无法获取服务商组合数据，请稍后重试。",
    ),
    "bundle_sync_failed": (
        status.HTTP_500_INTERNAL_SERVER_ERROR, "组合关系同步失败，请稍后重试。",
    ),
}


class BundleSyncView(RBACAPIView):
    """按第三方连接同步组合关系，并返回采集和入库统计。"""

    permission_map = {"POST": "inventory.bundles.sync"}
    audit_target_type = "integration_connection"
    audit_target_kwarg = "connection_id"

    def post(self, request, connection_id: int):
        # 1. 读取操作日志上下文，检查请求体是否为空。
        audit_context = build_audit_context(request)
        if request.body:
            return self._failed(
                request.user, connection_id, audit_context, "bundle_sync_body_not_allowed",
            )

        # 2. 默认增量同步，手动全量同步通过查询参数指定，请求体仍然留空。
        sync_mode = request.query_params.get("sync_mode", "incremental")
        if sync_mode not in ("incremental", "full") or len(request.query_params.getlist("sync_mode")) > 1:
            return self._failed(
                request.user, connection_id, audit_context, "bundle_sync_invalid_mode",
            )

        # 3. 服务层根据上次成功记录决定实际采集范围。
        try:
            result = sync_bundles(
                connection_id,
                start_date=BUNDLE_SYNC_START_DATE,
                end_date=timezone.localdate(),
                force_full=sync_mode == "full",
                operator=request.user,
                audit_context=audit_context,
            )
        except DjangoValidationError as exc:
            # 连接不存在或已停用时，沿用连接服务提供的错误码。
            errors = getattr(exc, "error_dict", {}).get("connection_id", ())
            code = next(
                (error.code for error in errors if error.code in BUNDLE_SYNC_ERRORS),
                "bundle_sync_invalid_connection",
            )
        except BundleSyncConflictError:
            code = "bundle_sync_conflict"
        except CredentialCryptoError:
            code = "bundle_sync_crypto_unavailable"
        except BundleQueryError as exc:
            code = exc.code if exc.code in BUNDLE_SYNC_ERRORS else "bundle_query_failed"
        except Exception:
            logger.error("同步组合关系失败，连接 ID=%s", connection_id)
            code = "bundle_sync_failed"
        else:
            # 4. 同步成功后，直接返回服务层的四项统计。
            return CustomResponse(data=result, message="组合关系同步成功。")

        return self._failed(request.user, connection_id, audit_context, code)

    def _failed(self, operator, connection_id, audit_context, code: str):
        """记录失败操作日志，并返回对应的 HTTP 状态和业务错误码。"""
        response_status, message = BUNDLE_SYNC_ERRORS[code]

        try:
            create_operation_log(
                operator=operator,
                module="inventory",
                action="inventory.sync_bundles",
                action_name="同步组合关系",
                target_type=self.audit_target_type,
                target_id=connection_id,
                result=OperationLog.Result.FAILED,
                failure_code=code,
                failure_message=message,
                audit_context=audit_context,
            )
        except Exception:
            logger.warning("组合关系同步失败日志写入失败，连接 ID=%s", connection_id)

        return CustomResponse(data={"code": code}, message=message, status=response_status)
