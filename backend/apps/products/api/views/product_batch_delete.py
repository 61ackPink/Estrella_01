"""
-*- coding: utf-8 -*-
@File  : product_batch_delete.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品批量安全删除接口
"""

from uuid import uuid4

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.services import build_audit_context
from apps.products.api.serializers import ProductBatchDeleteSerializer
from apps.rbac.permissions import HasRBACPermission
from common.api.responses import CustomResponse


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

        result = serializer.save(
            operator=request.user,
            audit_context=audit_context,
        )

        return CustomResponse(
            data=result,
            message="商品批量删除操作完成。",
            status=status.HTTP_200_OK,
        )
