"""
-*- coding: utf-8 -*-
@File  : connection.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 查询和维护海外仓连接
"""

import logging

from django.db.models import Exists, OuterRef
from rest_framework import status
from rest_framework.exceptions import ParseError, UnsupportedMediaType
from rest_framework.parsers import JSONParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.models import OperationLog
from apps.audit.services import build_audit_context, create_operation_log
from apps.data_collectors.models import WebCredential
from apps.data_collectors.services.bundle_sync_service import SYNC_BUNDLES_ACTION, SYNC_BUNDLES_ACTION_NAME
from apps.overseas_warehouse.api.serializers.connection import (
    ConnectionCreateSerializer,
    ConnectionInfoSerializer,
    ConnectionReadSerializer,
    ConnectionUpdateSerializer,
)
from apps.overseas_warehouse.exceptions import ConnectionServiceError
from apps.overseas_warehouse.models import OverseasWarehouseConnection
from apps.overseas_warehouse.services.connection_service import (
    create_connection,
    delete_connection,
    update_connection,
)
from apps.rbac.permissions import HasRBACPermission
from common.api.pagination import StandardPageNumberPagination
from common.api.responses import CustomResponse


logger = logging.getLogger(__name__)
ACTION_NAMES = {
    "create": "创建海外仓连接",
    "update": "修改海外仓连接",
    "delete": "删除海外仓连接",
    "save_web_account": "保存网页采集账号",
    "test_web_account": "测试网页采集账号",
    "sync_warehouses": "同步海外仓仓库",
    SYNC_BUNDLES_ACTION: SYNC_BUNDLES_ACTION_NAME,
}


def connection_info_queryset():
    """
    准备连接列表和详情要展示的普通信息及网页账号配置状态。

    Returns:
        只含展示字段和 web_account_configured 的连接查询集。
    """
    # 网页账号只看记录是否存在，随连接一次查出，无需逐条查凭据或解密。
    web_account = WebCredential.objects.filter(connection_id=OuterRef("pk"))
    return OverseasWarehouseConnection.objects.only(
        "id", "name", "provider_code", "is_active", "credentials_configured_at", "created_at", "updated_at",
    ).annotate(web_account_configured=Exists(web_account))


class ConnectionView(APIView):
    """给连接接口统一做登录校验，并处理创建和编辑的共同流程。"""
    permission_classes = [IsAuthenticated, HasRBACPermission]
    parser_classes = [JSONParser]
    audit_target_type = "overseas_warehouse_connection"
    audit_target_kwarg = "connection_id"

    def save_connection(self, request, *, serializer_class, service, action, connection_id=None):
        """校验请求，再调用保存服务。传入连接编号时走编辑，否则新建。"""
        audit_context = build_audit_context(request)
        try:
            serializer = serializer_class(data=request.data, partial=connection_id is not None)
        except ParseError:
            return self._fail(request, action, connection_id, audit_context,
                              "connection_invalid_json", "请求内容格式不正确。")
        except UnsupportedMediaType:
            return self._fail(request, action, connection_id, audit_context,
                              "connection_unsupported_media", "请求内容须使用 JSON。",
                              response_status=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE)
        if not serializer.is_valid():
            return self._fail(request, action, connection_id, audit_context,
                              "connection_invalid_input", "连接配置校验失败。", errors=serializer.errors)

        kwargs = serializer.validated_data
        if connection_id is not None:
            kwargs = {**kwargs, "connection_id": connection_id}

        try:
            connection = service(operator=request.user, audit_context=audit_context, **kwargs)
        except ConnectionServiceError as exc:
            response_status = {
                "connection_not_found": status.HTTP_404_NOT_FOUND,
                "credential_key_invalid": status.HTTP_503_SERVICE_UNAVAILABLE,
                "credentials_unreadable": status.HTTP_503_SERVICE_UNAVAILABLE,
                "connection_save_failed": status.HTTP_500_INTERNAL_SERVER_ERROR,
            }.get(exc.code, status.HTTP_400_BAD_REQUEST)
            return self._fail(request, action, connection_id, audit_context,
                              exc.code, str(exc), response_status=response_status)
        except Exception:
            # 底层异常可能带 SQL 或参数，运行日志留固定错误和连接编号即可。
            logger.error("保存海外仓连接失败 action=%s connection_id=%s", action, connection_id)
            return self._fail(request, action, connection_id, audit_context,
                              "connection_save_failed", "海外仓连接保存失败。",
                              response_status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        created = connection_id is None
        return CustomResponse(
            data=ConnectionInfoSerializer(connection).data,
            message="海外仓连接已创建。" if created else "海外仓连接已修改。",
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    def _fail(
        self, request, action, connection_id, audit_context, code, message, *,
        errors=None, response_status=status.HTTP_400_BAD_REQUEST,
    ):
        """记录一次连接操作失败，并返回前端能直接展示的安全错误。"""
        # 失败记录只用固定错误和路径编号，避免把校验输入或凭据放进日志。
        try:
            create_operation_log(
                operator=request.user, module="overseas_warehouse",
                action=f"overseas_warehouse_connections.{action}",
                action_name=ACTION_NAMES[action],
                target_type=self.audit_target_type, target_id=connection_id,
                result=OperationLog.Result.FAILED, failure_code=code, failure_message=message,
                audit_context=audit_context,
            )
        except Exception:
            logger.warning("海外仓连接失败日志写入失败 action=%s connection_id=%s", action, connection_id)
        return CustomResponse(
            data=errors if errors is not None else {"code": code, "message": message},
            message=message, status=response_status,
        )


class ConnectionListCreateView(ConnectionView):
    """同一个地址按请求方法分别提供列表和创建。"""
    permission_map = {
        "GET": "overseas_warehouse.view",
        "POST": "overseas_warehouse.manage_connections",
    }

    def get(self, request):
        """按页返回连接普通信息和两种凭据的配置状态。"""
        paginator = StandardPageNumberPagination()
        page = paginator.paginate_queryset(connection_info_queryset(), request, view=self)
        return paginator.get_paginated_response(ConnectionReadSerializer(page, many=True).data)

    def post(self, request):
        """用创建规则校验请求，保存一条带完整凭据的新连接。"""
        return self.save_connection(
            request, serializer_class=ConnectionCreateSerializer, service=create_connection, action="create",
        )


class ConnectionDetailView(ConnectionView):
    """负责按编号查看、修改或删除一条已有连接。"""
    permission_map = {
        "GET": "overseas_warehouse.view",
        "PATCH": "overseas_warehouse.manage_connections",
        "DELETE": "overseas_warehouse.manage_connections",
    }

    def get(self, request, connection_id):
        """读取普通配置，停用的连接也能查看，方便管理员排查。"""
        connection = connection_info_queryset().filter(pk=connection_id).first()
        if connection is None:
            message = "海外仓连接不存在。"
            return CustomResponse(
                data={"code": "connection_not_found", "message": message},
                message=message,
                status=status.HTTP_404_NOT_FOUND,
            )
        return CustomResponse(
            data=ConnectionReadSerializer(connection).data,
            message="获取海外仓连接详情成功。",
        )

    def patch(self, request, connection_id):
        """只修改请求中提交的配置，留空的凭据由连接服务原样保留。"""
        return self.save_connection(
            request, serializer_class=ConnectionUpdateSerializer, service=update_connection,
            action="update", connection_id=connection_id,
        )

    def delete(self, request, connection_id):
        """删除路径指定的连接，返回原编号或可读的失败原因。"""
        audit_context = build_audit_context(request)
        try:
            deleted_id = delete_connection(
                connection_id=connection_id, operator=request.user, audit_context=audit_context,
            )
        except ConnectionServiceError as exc:
            response_status = {
                "connection_not_found": status.HTTP_404_NOT_FOUND,
                "connection_in_use": status.HTTP_409_CONFLICT,
            }.get(exc.code, status.HTTP_500_INTERNAL_SERVER_ERROR)
            return self._fail(
                request, "delete", connection_id, audit_context,
                exc.code, str(exc), response_status=response_status,
            )
        except Exception:
            # 数据库异常可能带内部参数，运行日志只记连接编号，失败响应也用固定文案。
            logger.error("删除海外仓连接失败 connection_id=%s", connection_id)
            return self._fail(
                request, "delete", connection_id, audit_context,
                "connection_delete_failed", "海外仓连接删除失败，请稍后重试。",
                response_status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        return CustomResponse(
            data={"deleted_connection_id": deleted_id},
            message="海外仓连接已删除。",
        )
