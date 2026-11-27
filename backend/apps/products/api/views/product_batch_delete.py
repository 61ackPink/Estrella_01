"""
-*- coding: utf-8 -*-
@File  : product_batch_delete.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品批量安全删除接口
"""

import logging
from uuid import uuid4

from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.models import OperationLog
from apps.audit.services import build_audit_context, create_operation_log
from apps.products.api.serializers import ProductBatchDeleteSerializer
from apps.rbac.permissions import HasRBACPermission
from common.api.responses import CustomResponse


logger = logging.getLogger(__name__)


class ProductBatchDeleteFailed(APIException):
    """商品批量删除发生未预期内部异常。"""

    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    default_detail = {
        "code": "product_batch_delete_failed",
        "message": "商品批量删除失败，请稍后重试。",
    }
    default_code = "product_batch_delete_failed"


class ProductBatchDeleteView(APIView):
    """逐项安全删除商品并返回每个商品的处理结果。"""

    permission_classes = [IsAuthenticated, HasRBACPermission]
    permission_map = {"POST": "products.delete"}
    audit_target_type = "product"

    def post(self, request):
        """使用动作接口和同一批次编号执行全部单项删除。"""
        serializer = ProductBatchDeleteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        audit_context = build_audit_context(request)
        if not audit_context.get("batch_id"):
            audit_context["batch_id"] = str(uuid4())

        try:
            result = serializer.save(
                operator=request.user,
                audit_context=audit_context,
            )
        except Exception as exc:
            logger.exception(
                "商品批量删除发生未预期异常，requested_count=%s，"
                "user_id=%s",
                len(serializer.validated_data["product_ids"]),
                request.user.pk,
            )
            _record_batch_delete_failure(
                request=request,
                requested_count=len(
                    serializer.validated_data["product_ids"]
                ),
                audit_context=audit_context,
            )
            raise ProductBatchDeleteFailed() from exc

        return CustomResponse(
            data=result,
            message="商品批量删除操作完成。",
            status=status.HTTP_200_OK,
        )


def _record_batch_delete_failure(
    *,
    request,
    requested_count,
    audit_context,
):
    """尽力记录不含商品清单和内部异常详情的整批失败。"""
    try:
        create_operation_log(
            operator=request.user,
            module="products",
            action="products.delete",
            action_name="批量删除商品",
            target_type="product",
            target_id="",
            target_name="",
            changes={"requested_count": requested_count},
            result=OperationLog.Result.FAILED,
            failure_code="product_batch_delete_failed",
            failure_message="商品批量删除发生内部异常。",
            audit_context=audit_context,
        )
    except Exception:
        logger.exception(
            "商品批量删除失败日志写入失败，requested_count=%s，"
            "user_id=%s",
            requested_count,
            request.user.pk,
        )
