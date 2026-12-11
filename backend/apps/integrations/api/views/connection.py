"""
-*- coding: utf-8 -*-
@File  : connection.py
@Author: 61ackPink
@Time : 2026/12/8 10:58
@Desc : 第三方连接视图
"""
import logging

from django.core.exceptions import ValidationError as DjangoValidationError
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.parsers import JSONParser

from apps.audit.services import build_audit_context
from apps.integrations.api.serializers.connection import (
    ConnectionCreateSerializer,
    ConnectionCredentialSerializer,
    ConnectionInfoSerializer,
    ConnectionUpdateSerializer
)
from apps.integrations.models import IntegrationConnection
from apps.integrations.services.connections import (
    ConnectionInUseError,
    create_connection,
    delete_connection,
    update_connection,
    update_connection_credentials,
)
from apps.integrations.services.credential_crypto import CredentialCryptoError
from apps.rbac.api.base import RBACAPIView
from common.api.pagination import StandardPageNumberPagination
from common.api.responses import CustomResponse

logger = logging.getLogger(__name__)


class ConnectionView(RBACAPIView):
    """
    操作连接：创建、查看
    """
    permission_map = {
        "GET": "integrations.connection.view",
        "POST": "integrations.connection.create",
    }
    parser_classes = [JSONParser]
    audit_target_type = "integration_connection"

    def get(self, request):
        """
        查看
        分页返回第三方连接的公开信息，最新创建的排在前面
        Args:
            request:

        Returns:

        """
        connections = IntegrationConnection.objects.only(
            "id", "name", "provider_code", "is_active"
        ).order_by("-id")

        paginator = StandardPageNumberPagination()
        page = paginator.paginate_queryset(connections, request, view=self)
        serializer = ConnectionInfoSerializer(page, many=True)

        return paginator.get_paginated_response(serializer.data)

    def post(self, request):
        """
        创建
        Args:
            request:

        Returns:

        """
        # 1. 登录和权限由 DRF 先检查。进入这里后校验请求数据
        serializer = ConnectionCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        # 2. 保存连接，并把当前用户和请求信息交给操作日志
        try:
            connection = create_connection(
                **serializer.validated_data,
                operator=request.user,
                audit_context=build_audit_context(request),
            )
        except DjangoValidationError as exc:
            detail = exc.message_dict if hasattr(exc, "message_dict") else exc.messages
            raise ValidationError(detail) from None
        except CredentialCryptoError:
            return CustomResponse(
                message="凭据加密暂不可用，请联系管理员。",
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        except Exception:
            logger.error("新增第三方连接失败。")
            return CustomResponse(
                message="第三方连接保存失败，请稍后重试。",
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        # 3. 返回连接的公开信息。
        return CustomResponse(
            data=ConnectionInfoSerializer(connection).data,
            message="第三方连接已创建。",
            status=status.HTTP_201_CREATED,
        )
        pass


class ConnectionDetailView(RBACAPIView):
    """
    连接详情
    """
    permission_map = {
        "GET": "integrations.connection.view",
        "PATCH": "integrations.connection.update",
        "DELETE": "integrations.connection.delete",
    }
    parser_classes = [JSONParser]
    audit_target_type = "integration_connection"
    audit_target_kwarg = "connection_id"

    def get(self, request, connection_id: int):
        connections = IntegrationConnection.objects.only(
            "id", "name", "provider_code", "is_active"
        )
        connection = get_object_or_404(connections, pk=connection_id)
        serializer = ConnectionInfoSerializer(connection)

        return CustomResponse(
            data=serializer.data,
            message="获取第三方连接详情成功。",
        )

    def patch(self, request, connection_id: int):
        """修改指定连接的名称或启停状态。"""
        serializer = ConnectionUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            connection = update_connection(
                connection_id=connection_id,
                updates=serializer.validated_data,
                operator=request.user,
                audit_context=build_audit_context(request),
            )
        except IntegrationConnection.DoesNotExist:
            raise NotFound("第三方连接不存在。") from None
        except DjangoValidationError as exc:
            detail = exc.message_dict if hasattr(exc, "message_dict") else exc.messages
            raise ValidationError(detail) from None
        except Exception:
            logger.error("修改第三方连接失败，连接 ID=%s", connection_id)
            return CustomResponse(
                message="第三方连接修改失败，请稍后重试。",
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        return CustomResponse(
            data=ConnectionInfoSerializer(connection).data,
            message="第三方连接已修改。",
            status=status.HTTP_200_OK,
        )

    def delete(self, request, connection_id: int):
        """
        删除指定连接，返回被删除的连接 ID
        Args:
            request:
            connection_id:

        Returns:

        """
        try:
            delete_connection(
                connection_id=connection_id,
                operator=request.user,
                audit_context=build_audit_context(request),
            )
        except IntegrationConnection.DoesNotExist:
            raise NotFound("第三方连接不存在。") from None
        except ConnectionInUseError as exc:
            return CustomResponse(
                message=str(exc),
                status=status.HTTP_409_CONFLICT,
            )
        except Exception:
            logger.error("删除第三方连接失败，连接 ID=%s", connection_id)
            return CustomResponse(
                message="第三方连接删除失败，请稍后重试。",
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        return CustomResponse(
            data={"deleted_connection_id": connection_id},
            message="第三方连接已删除。",
            status=status.HTTP_200_OK,
        )


class ConnectionCredentialView(RBACAPIView):
    """
    修改第三方连接凭据
    """
    permission_map = {
        "PATCH": "integrations.connection.credentials",
    }
    parser_classes = [JSONParser]
    audit_target_type = "integration_connection"
    audit_target_kwarg = "connection_id"

    def patch(self, request, connection_id: int):
        """按授权方式更新凭据，保留未提交的分组。"""

        # 1. 独立校验凭据修改权限后，只接收凭据字段。
        serializer = ConnectionCredentialSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        # 2. 由服务层合并、校验并加密保存凭据，同时记录操作日志。
        try:
            connection = update_connection_credentials(
                connection_id=connection_id,
                credentials=serializer.validated_data["credentials"],
                operator=request.user,
                audit_context=build_audit_context(request),
            )
        except IntegrationConnection.DoesNotExist:
            raise NotFound("第三方连接不存在。") from None
        except DjangoValidationError as exc:
            detail = exc.message_dict if hasattr(exc, "message_dict") else exc.messages
            raise ValidationError(detail) from None
        except CredentialCryptoError:
            return CustomResponse(
                message="凭据加解密暂不可用，请联系管理员。",
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        except Exception:
            logger.error("修改第三方连接凭据失败，连接 ID=%s", connection_id)
            return CustomResponse(
                message="第三方连接凭据修改失败，请稍后重试。",
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        # 3. 仅返回连接的公开信息，不返回凭据或密文。
        return CustomResponse(
            data=ConnectionInfoSerializer(connection).data,
            message="第三方连接凭据已修改。",
            status=status.HTTP_200_OK,
        )



