"""
-*- coding: utf-8 -*-
@File  : product_batch_category.py
@Author: 61ackPink
@Time  : 2026/11/21
@Desc  : 商品批量分类操作接口
"""

from uuid import uuid4

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.services import build_audit_context
from apps.products.api.serializers import (
    ProductBatchCategoryUpdateSerializer,
)
from apps.rbac.permissions import HasRBACPermission
from common.api.responses import CustomResponse


class ProductBatchCategoryUpdateView(APIView):
    """批量添加或移除商品分类并返回每个商品的处理结果。"""

    permission_classes = [IsAuthenticated, HasRBACPermission]
    permission_map = {"PATCH": "products.update"}
    audit_target_type = "product"

    def patch(self, request):
        """使用同一批次编号执行并记录全部单项分类修改。"""
        serializer = ProductBatchCategoryUpdateSerializer(data=request.data)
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
            message="商品批量分类操作完成。",
            status=status.HTTP_200_OK,
        )
