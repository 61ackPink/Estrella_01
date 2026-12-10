"""
-*- coding: utf-8 -*-
@File  : sync.py
@Author: 61ackPink
@Time  : 2026/12/8
@Desc  : 按连接同步服务商仓库清单
"""

import logging

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError

from apps.audit.services import build_audit_context
from apps.integrations.services.credential_crypto import CredentialCryptoError
from apps.integrations.warehouse.query import WarehouseQueryError
from apps.rbac.api.base import RBACAPIView
from apps.warehouse.services.sync_service import WarehouseSyncConflictError, sync_connection_warehouses
from common.api.responses import CustomResponse


logger = logging.getLogger(__name__)

WAREHOUSE_QUERY_ERRORS = {
    "warehouse_query_timeout": (status.HTTP_504_GATEWAY_TIMEOUT, "查询服务商仓库超时。"),
    "warehouse_query_failed": (status.HTTP_502_BAD_GATEWAY, "服务商仓库清单暂时无法获取。"),
}


class WarehouseSyncView(RBACAPIView):
    """同步指定连接的仓库清单，并返回变更数量和缺失编码。"""

    permission_map = {"POST": "warehouse.catalog.sync"}
    audit_target_type = "integration_connection"
    audit_target_kwarg = "connection_id"

    def post(self, request, connection_id: int):
        if request.body:
            return CustomResponse(
                message="同步仓库使用已保存的连接，请将请求体留空。",
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            result = sync_connection_warehouses(
                connection_id,
                operator=request.user,
                audit_context=build_audit_context(request),
            )
        except DjangoValidationError as exc:
            field_errors = getattr(exc, "error_dict", {}).get("connection_id", ())
            if any(error.code == "connection_not_found" for error in field_errors):
                raise NotFound("第三方连接不存在。") from None
            detail = exc.message_dict if hasattr(exc, "message_dict") else exc.messages
            raise ValidationError(detail) from None
        except WarehouseSyncConflictError as exc:
            return CustomResponse(message=str(exc), status=status.HTTP_409_CONFLICT)
        except CredentialCryptoError:
            return CustomResponse(
                message="暂时无法读取连接凭据，请联系管理员。",
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        except WarehouseQueryError as exc:
            response_status, message = WAREHOUSE_QUERY_ERRORS.get(
                exc.code, WAREHOUSE_QUERY_ERRORS["warehouse_query_failed"],
            )
            return CustomResponse(
                data={"code": exc.code}, message=message, status=response_status,
            )
        except Exception:
            logger.error("同步仓库清单失败，连接 ID=%s", connection_id)
            return CustomResponse(
                message="仓库清单同步失败，请稍后重试。",
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        return CustomResponse(data=result, message="仓库清单同步成功。")
