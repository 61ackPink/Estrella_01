"""
-*- coding: utf-8 -*-
@File  : product.py
@Author: 61ackPink
@Time  : 2026/11/21
@Desc  : 商品草稿创建、列表和详情查询接口
"""

from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.services import build_audit_context
from apps.products.api.serializers import (
    ProductCreateSerializer,
    ProductDetailInfoSerializer,
    ProductListInfoSerializer,
    ProductQuerySerializer,
)
from apps.products.services import get_product_queryset
from apps.rbac.permissions import HasRBACPermission
from common.api.pagination import StandardPageNumberPagination
from common.api.responses import CustomResponse


class ProductListView(APIView):
    """分页查看商品主档。"""

    permission_classes = [IsAuthenticated, HasRBACPermission]
    permission_map = {
        "GET": "products.view",
        "POST": "products.create",
    }
    audit_target_type = "product"
    audit_target_kwarg = "product_id"

    def get(self, request):
        """搜索、筛选并分页返回商品普通信息。"""
        query_serializer = ProductQuerySerializer(
            data=request.query_params,
        )
        query_serializer.is_valid(raise_exception=True)
        products = get_product_queryset(
            filters=query_serializer.validated_data,
        )
        paginator = StandardPageNumberPagination()
        page_data = paginator.paginate_queryset(
            products,
            request,
            view=self,
        )

        return paginator.get_paginated_response(
            ProductListInfoSerializer(
                page_data,
                many=True,
                context={"request": request},
            ).data,
        )

    def post(self, request):
        """创建固定为草稿状态的商品主档。"""
        serializer = ProductCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        product = serializer.save(
            operator=request.user,
            audit_context=build_audit_context(request),
        )

        return CustomResponse(
            data=ProductDetailInfoSerializer(
                product,
                context={"request": request},
            ).data,
            message="商品创建成功。",
            status=status.HTTP_201_CREATED,
        )


class ProductDetailView(APIView):
    """查看单个商品主档普通信息。"""

    permission_classes = [IsAuthenticated, HasRBACPermission]
    permission_map = {"GET": "products.view"}

    def get(self, request, product_id):
        """返回商品普通字段和公开关系，不读取敏感资料。"""
        product = get_object_or_404(
            get_product_queryset(),
            pk=product_id,
        )

        return CustomResponse(
            data=ProductDetailInfoSerializer(
                product,
                context={"request": request},
            ).data,
            message="获取商品详情成功。",
            status=status.HTTP_200_OK,
        )
