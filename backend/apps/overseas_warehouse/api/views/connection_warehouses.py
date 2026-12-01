"""
-*- coding: utf-8 -*-
@File  : connection_warehouses.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 读取所选账号开通的全部仓库
"""

import logging

from rest_framework import status
from rest_framework.exceptions import ParseError, UnsupportedMediaType

from apps.audit.models import OperationLog
from apps.audit.services import build_audit_context, create_operation_log
from apps.overseas_warehouse.api.errors import connection_request_error_status
from apps.overseas_warehouse.api.serializers.warehouse_status import WarehouseStatusSerializer
from apps.overseas_warehouse.api.views.connection import ConnectionView
from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.services.warehouse_query_service import list_connection_warehouses
from apps.overseas_warehouse.services.warehouse_sync_service import sync_connection_warehouses
from apps.overseas_warehouse.services.warehouse_visibility_service import set_warehouse_status
from common.api.responses import CustomResponse


logger = logging.getLogger(__name__)


class ConnectionWarehousesView(ConnectionView):
    """给连接管理员返回该账号在元仓开通的全部仓库。"""

    permission_map = {"GET": "overseas_warehouse.manage_connections"}

    def get(self, request, connection_id):
        """返回路径指定账号的实时仓库清单，供页面浏览和选仓。"""
        try:
            warehouses = list_connection_warehouses(connection_id)
        except ConnectionServiceError as exc:
            return CustomResponse(
                data={"code": exc.code, "message": str(exc)},
                message=str(exc),
                status=connection_request_error_status(exc.code),
            )
        except Exception:
            # 查询异常可能带请求上下文，只记录编号，浏览器只收到固定提示。
            logger.error("读取海外仓仓库失败 connection_id=%s", connection_id)
            message = "仓库清单读取失败，请稍后重试。"
            return CustomResponse(
                data={"code": "warehouse_list_failed", "message": message},
                message=message,
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        return CustomResponse(data={"warehouses": warehouses}, message="仓库清单读取成功。")


class WarehouseSyncView(ConnectionView):
    """让连接管理员手动更新该账号保存在本地的仓库清单。"""

    permission_map = {"POST": "overseas_warehouse.manage_connections"}

    def post(self, request, connection_id):
        """用路径指定的连接同步仓库，返回同步时间和开通仓数量。"""
        audit_context = build_audit_context(request)
        # 只信服务商查到的清单，不接收页面提交的仓库资料或凭据。
        if request.body:
            return self._fail(
                request, "sync_warehouses", connection_id, audit_context,
                "warehouse_sync_body_not_allowed", "同步仓库请不要提交请求体。",
            )
        try:
            result = sync_connection_warehouses(
                connection_id=connection_id, operator=request.user, audit_context=audit_context,
            )
        except ConnectionServiceError as exc:
            return self._fail(
                request, "sync_warehouses", connection_id, audit_context, exc.code, str(exc),
                response_status=connection_request_error_status(exc.code),
            )
        except Exception:
            # 数据库和元仓异常可能带内部信息，日志只记连接编号。
            logger.error("同步海外仓仓库失败 connection_id=%s", connection_id)
            return self._fail(
                request, "sync_warehouses", connection_id, audit_context,
                "warehouse_sync_failed", "仓库同步失败，请稍后重试。",
                response_status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        return CustomResponse(data=result, message="仓库同步成功。")


class WarehouseStatusView(ConnectionView):
    """让连接管理员修改一个仓库在平台的启用状态。"""

    permission_map = {"PATCH": "overseas_warehouse.manage_connections"}

    def patch(self, request, connection_id):
        """接收目标状态，保存设置后返回仓库编码和最终状态。"""
        audit_context = build_audit_context(request)
        try:
            serializer = WarehouseStatusSerializer(data=request.data)
        except ParseError:
            return self._status_failed(
                request, connection_id, audit_context,
                "warehouse_status_invalid_json", "请求内容格式不正确。", status.HTTP_400_BAD_REQUEST,
            )
        except UnsupportedMediaType:
            return self._status_failed(
                request, connection_id, audit_context,
                "warehouse_status_unsupported_media", "请求内容须使用 JSON。", status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            )
        if not serializer.is_valid():
            return self._status_failed(
                request, connection_id, audit_context,
                "warehouse_status_invalid_input", "仓库状态校验失败。", status.HTTP_400_BAD_REQUEST,
                errors=serializer.errors,
            )
        try:
            result = set_warehouse_status(
                connection_id=connection_id, operator=request.user,
                audit_context=audit_context, **serializer.validated_data,
            )
        except ConnectionServiceError as exc:
            response_status = (
                status.HTTP_400_BAD_REQUEST if exc.code == "warehouse_not_available"
                else connection_request_error_status(exc.code)
            )
            return self._status_failed(
                request, connection_id, audit_context, exc.code, str(exc), response_status,
            )
        except Exception:
            # 不打印请求体或底层异常，避免不必要的外部上下文进入日志。
            logger.error("保存海外仓仓库状态失败 connection_id=%s", connection_id)
            return self._status_failed(
                request, connection_id, audit_context, "warehouse_status_failed",
                "仓库状态保存失败，请稍后重试。", status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        return CustomResponse(data=result, message="仓库状态已保存。")

    def _status_failed(self, request, connection_id, audit_context, code, message, response_status, *, errors=None):
        """只记录固定失败原因和连接编号，并给前端安全的错误提示。"""
        try:
            create_operation_log(
                operator=request.user, module="overseas_warehouse",
                action="overseas_warehouse_warehouses.change_status", action_name="修改海外仓仓库状态",
                target_type=self.audit_target_type, target_id=connection_id,
                result=OperationLog.Result.FAILED, failure_code=code, failure_message=message,
                audit_context=audit_context,
            )
        except Exception:
            logger.warning("仓库状态失败日志写入失败 connection_id=%s", connection_id)
        return CustomResponse(
            data=errors if errors is not None else {"code": code, "message": message},
            message=message,
            status=response_status,
        )
