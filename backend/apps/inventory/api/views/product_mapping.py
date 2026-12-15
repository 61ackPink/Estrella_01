"""
-*- coding: utf-8 -*-
@File  : product_mapping.py
@Author: 61ackPink
@Time : 2026/12/15
@Desc : 搜索内部商品，建立、修改和解除海外仓商品关联
"""

import logging

from django.core.exceptions import ValidationError
from rest_framework import status
from rest_framework.parsers import JSONParser

from apps.audit.models import OperationLog
from apps.audit.services import build_audit_context, create_operation_log
from apps.integrations.services.credential_crypto import CredentialCryptoError
from apps.integrations.warehouse.error import ProductQueryError
from apps.inventory.api.serializers.product_mapping import (
    ProductMappingCreateSerializer,
    ProductMappingInfoSerializer,
    ProductMappingOptionQuerySerializer,
    ProductMappingOptionSerializer,
    ProductMappingUpdateSerializer,
)
from apps.inventory.services.product_mapping_service import (
    create_mapping, delete_mapping, get_product_options, update_mapping,
)
from apps.rbac.api.base import RBACAPIView
from common.api.pagination import StandardPageNumberPagination
from common.api.responses import CustomResponse


logger = logging.getLogger(__name__)


class ProductMappingOptionView(RBACAPIView):
    """分页搜索当前站点可供关联的内部商品。"""

    permission_map = {"GET": "inventory.product_mapping.manage"}

    def get(self, request):
        serializer = ProductMappingOptionQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        query = serializer.validated_data

        try:
            products = get_product_options(
                connection_id=query["connection_id"],
                warehouse_id=query["warehouse_id"],
                keyword=query.get("keyword", ""),
            )
        except ValidationError as exc:
            response_status = status.HTTP_404_NOT_FOUND if exc.code == "warehouse_not_available" else status.HTTP_400_BAD_REQUEST
            return CustomResponse(data={"code": exc.code}, message=exc.messages[0], status=response_status)

        paginator = StandardPageNumberPagination()
        page = paginator.paginate_queryset(products, request, view=self)
        return paginator.get_paginated_response(ProductMappingOptionSerializer(page, many=True).data)


class _ProductMappingView(RBACAPIView):
    """统一处理关联操作的业务错误和失败日志，成功日志由服务层随业务提交。"""

    success_status = status.HTTP_200_OK
    parser_classes = [JSONParser]
    audit_target_type = "product_mapping"
    audit_target_kwarg = "mapping_id"

    def _save(self, request, service, **params):
        audit_context = build_audit_context(request)
        try:
            mapping = service(**params, operator=request.user, audit_context=audit_context)
        except ValidationError as exc:
            # 连接服务可能按字段返回错误，凭据配置错误只展示固定提示。
            errors = getattr(exc, "error_dict", {}).get("connection_id", [])
            code = errors[0].code if errors else getattr(exc, "code", None)
            if code:
                message = exc.messages[0]
            else:
                code = "product_mapping_invalid_connection"
                message = "请检查服务商是否支持商品查询及连接凭据是否完整。"

            response_status = status.HTTP_400_BAD_REQUEST
            if code in {
                "connection_not_found", "warehouse_not_available", "product_not_found",
                "product_sku_not_found", "product_mapping_not_found",
            }:
                response_status = status.HTTP_404_NOT_FOUND
            elif code in {"product_already_mapped", "product_sku_already_mapped", "product_mapping_conflict"}:
                response_status = status.HTTP_409_CONFLICT
        except ProductQueryError as exc:
            code, message = exc.code, str(exc)
            response_status = {
                "product_query_timeout": status.HTTP_504_GATEWAY_TIMEOUT,
                "product_total_changed": status.HTTP_409_CONFLICT,
            }.get(code, status.HTTP_502_BAD_GATEWAY)
        except CredentialCryptoError:
            code, message = "product_mapping_crypto_unavailable", "暂时无法读取连接凭据，请联系管理员。"
            response_status = status.HTTP_503_SERVICE_UNAVAILABLE
        except Exception:
            logger.error("商品关联操作失败，连接 ID=%s，操作=%s", params["connection_id"], self.action)
            code, message = "product_mapping_failed", "商品关联操作失败，请稍后重试。"
            response_status = status.HTTP_500_INTERNAL_SERVER_ERROR
        else:
            data = ProductMappingInfoSerializer(mapping).data if mapping is not None else None
            return CustomResponse(data=data, message=f"{self.action_name}成功。", status=self.success_status)

        # 入库事务已回滚，单独记录失败原因，不保存完整请求或底层异常。
        try:
            create_operation_log(
                operator=request.user,
                module="inventory",
                action=f"inventory.product_mapping.{self.action}",
                action_name=self.action_name,
                target_type=self.audit_target_type,
                target_id=params.get("mapping_id", ""),
                target_name=params.get("product_sku", ""),
                changes={"connection_id": params["connection_id"]},
                result=OperationLog.Result.FAILED,
                failure_code=code,
                failure_message=message,
                audit_context=audit_context,
            )
        except Exception:
            logger.warning("商品关联失败日志写入失败，连接 ID=%s", params["connection_id"])

        return CustomResponse(data={"code": code}, message=message, status=response_status)


class ProductMappingView(_ProductMappingView):
    """将海外仓 SKU 关联到内部商品。"""

    permission_map = {"POST": "inventory.product_mapping.manage"}
    action = "create"
    action_name = "建立商品关联"
    success_status = status.HTTP_201_CREATED

    def post(self, request):
        serializer = ProductMappingCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return self._save(request, create_mapping, **serializer.validated_data)


class ProductMappingDetailView(_ProductMappingView):
    """保留原海外仓 SKU，只更换内部商品。"""

    permission_map = {"PATCH": "inventory.product_mapping.manage"}
    action = "update"
    action_name = "修改商品关联"

    def patch(self, request, mapping_id: int):
        serializer = ProductMappingUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return self._save(request, update_mapping, mapping_id=mapping_id, **serializer.validated_data)


class ProductMappingDeleteView(_ProductMappingView):
    """使用路径中的连接 ID 和关联 ID 解除关联，不删除商品主档。"""

    permission_map = {"DELETE": "inventory.product_mapping.manage"}
    action = "delete"
    action_name = "解除商品关联"

    def delete(self, request, connection_id: int, mapping_id: int):
        if request.body:
            return CustomResponse(
                data={"code": "product_mapping_body_not_allowed"},
                message="解除商品关联时请将请求体留空。",
                status=status.HTTP_400_BAD_REQUEST,
            )
        return self._save(request, delete_mapping, connection_id=connection_id, mapping_id=mapping_id)
