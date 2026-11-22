"""
-*- coding: utf-8 -*-
@File  : tag.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品标签管理接口
"""

from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.services import build_audit_context
from apps.products.api.serializers import (
    ProductTagCreateSerializer,
    ProductTagInfoSerializer,
    ProductTagQuerySerializer,
    ProductTagUpdateSerializer,
)
from apps.products.exceptions import ProductTagManageError
from apps.products.models import ProductTag
from apps.products.services import delete_product_tag
from apps.rbac.permissions import HasRBACPermission
from common.api.pagination import StandardPageNumberPagination
from common.api.responses import CustomResponse


class ProductTagListCreateView(APIView):
    """查看和创建商品标签。"""

    permission_classes = [IsAuthenticated, HasRBACPermission]
    permission_map = {
        "GET": (
            "products.view",
            "products_taxonomy.view",
        ),
        "POST": "products.manage_taxonomy",
    }
    audit_target_type = "product_tag"
    audit_target_kwarg = "tag_id"

    def get(self, request):
        """搜索、筛选并分页返回商品标签。"""
        query_serializer = ProductTagQuerySerializer(
            data=request.query_params,
        )
        query_serializer.is_valid(raise_exception=True)
        tags = ProductTag.objects.annotate(
            product_count=Count("products", distinct=True),
        ).order_by("name", "id")
        keyword = query_serializer.validated_data.get("keyword", "")
        is_active = query_serializer.validated_data.get("is_active")

        if keyword:
            tags = tags.filter(
                Q(name__icontains=keyword)
                | Q(description__icontains=keyword)
            )

        if is_active is not None:
            tags = tags.filter(is_active=is_active)

        paginator = StandardPageNumberPagination()
        page_data = paginator.paginate_queryset(tags, request, view=self)

        return paginator.get_paginated_response(
            ProductTagInfoSerializer(page_data, many=True).data,
        )

    def post(self, request):
        """创建商品标签。"""
        serializer = ProductTagCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        tag = serializer.save(
            operator=request.user,
            audit_context=build_audit_context(request),
        )
        tag.product_count = 0

        return CustomResponse(
            data=ProductTagInfoSerializer(tag).data,
            message="商品标签创建成功。",
            status=status.HTTP_201_CREATED,
        )


class ProductTagDetailView(APIView):
    """查看、修改和删除商品标签。"""

    permission_classes = [IsAuthenticated, HasRBACPermission]
    permission_map = {
        "GET": (
            "products.view",
            "products_taxonomy.view",
        ),
        "PATCH": "products.manage_taxonomy",
        "DELETE": "products.manage_taxonomy",
    }
    audit_target_type = "product_tag"
    audit_target_kwarg = "tag_id"

    def get(self, request, tag_id):
        """查看标签详情。"""
        tag = get_object_or_404(
            ProductTag.objects.annotate(
                product_count=Count("products", distinct=True),
            ),
            pk=tag_id,
        )

        return CustomResponse(
            data=ProductTagInfoSerializer(tag).data,
            message="获取商品标签成功。",
            status=status.HTTP_200_OK,
        )

    def patch(self, request, tag_id):
        """修改标签基础信息或启用状态。"""
        tag = get_object_or_404(ProductTag, pk=tag_id)
        serializer = ProductTagUpdateSerializer(
            tag,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)

        try:
            tag = serializer.save(
                operator=request.user,
                audit_context=build_audit_context(request),
            )
        except ProductTagManageError as exc:
            _raise_tag_error(exc)

        tag.product_count = tag.products.count()

        return CustomResponse(
            data=ProductTagInfoSerializer(tag).data,
            message="商品标签修改成功。",
            status=status.HTTP_200_OK,
        )

    def delete(self, request, tag_id):
        """删除标签及商品标签关系。"""
        get_object_or_404(ProductTag, pk=tag_id)

        try:
            affected_count = delete_product_tag(
                tag_id=tag_id,
                operator=request.user,
                audit_context=build_audit_context(request),
            )
        except ProductTagManageError as exc:
            _raise_tag_error(exc)

        return CustomResponse(
            data={"affected_product_count": affected_count},
            message="商品标签删除成功。",
            status=status.HTTP_200_OK,
        )


def _raise_tag_error(exc):
    """将标签业务异常转换为稳定 HTTP 错误。"""
    if exc.code == "product_tag_not_found":
        raise NotFound(exc.message) from exc

    raise ValidationError(
        {
            "code": exc.code,
            "message": exc.message,
        }
    ) from exc
