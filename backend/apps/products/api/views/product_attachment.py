"""
-*- coding: utf-8 -*-
@File  : product_attachment.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品附件创建、列表和详情接口
"""

from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.services import build_audit_context
from apps.products.api.serializers import (
    ProductAttachmentCreateSerializer,
    ProductAttachmentInfoSerializer,
)
from apps.products.models import Product, ProductAttachment
from apps.rbac.permissions import HasRBACPermission
from common.api.pagination import StandardPageNumberPagination
from common.api.responses import CustomResponse


class ProductAttachmentListCreateView(APIView):
    """分页查看或创建指定商品的附件。"""

    permission_classes = [IsAuthenticated, HasRBACPermission]
    permission_map = {
        "GET": "products.view_attachments",
        "POST": "products.manage_attachments",
    }
    audit_target_type = "product"
    audit_target_kwarg = "product_id"

    def get(self, request, product_id):
        """按创建时间倒序分页返回附件安全元数据。"""
        product = get_object_or_404(Product, pk=product_id)
        attachments = ProductAttachment.objects.select_related(
            "created_by",
            "updated_by",
        ).filter(
            product=product,
        ).order_by(
            "-created_at",
            "-id",
        )
        paginator = StandardPageNumberPagination()
        page_data = paginator.paginate_queryset(
            attachments,
            request,
            view=self,
        )

        return paginator.get_paginated_response(
            ProductAttachmentInfoSerializer(
                page_data,
                many=True,
            ).data,
        )

    def post(self, request, product_id):
        """创建实际文件或外部链接附件。"""
        product = get_object_or_404(Product, pk=product_id)
        serializer = ProductAttachmentCreateSerializer(
            data=request.data,
            context={
                "request": request,
                "product_id": product.pk,
                "audit_context": build_audit_context(request),
            },
        )
        serializer.is_valid(raise_exception=True)
        attachment = serializer.save()

        return CustomResponse(
            data=ProductAttachmentInfoSerializer(attachment).data,
            message="商品附件创建成功。",
            status=status.HTTP_201_CREATED,
        )


class ProductAttachmentDetailView(APIView):
    """查看指定商品下的单个附件安全元数据。"""

    permission_classes = [IsAuthenticated, HasRBACPermission]
    permission_map = {"GET": "products.view_attachments"}
    audit_target_type = "product_attachment"
    audit_target_kwarg = "attachment_id"

    def get(self, request, product_id, attachment_id):
        """附件与路径商品不匹配时按不存在处理。"""
        attachment = get_object_or_404(
            ProductAttachment.objects.select_related(
                "created_by",
                "updated_by",
            ),
            pk=attachment_id,
            product_id=product_id,
        )

        return CustomResponse(
            data=ProductAttachmentInfoSerializer(attachment).data,
            message="获取商品附件成功。",
            status=status.HTTP_200_OK,
        )
