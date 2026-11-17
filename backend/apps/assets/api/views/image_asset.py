"""
-*- coding: utf-8 -*-
@File  : image_asset.py
@Author: 61ackPink
@Time  : 2026/11/17
@Desc  : 图片资源上传、列表、详情和删除接口
"""

from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.assets.api.serializers import (
    ImageAssetInfoSerializer,
    ImageAssetQuerySerializer,
    ImageAssetUploadSerializer,
)
from apps.assets.exceptions import ImageAssetManageError
from apps.assets.models import ImageAsset
from apps.assets.services import delete_image_asset
from apps.audit.models import OperationLog
from apps.audit.services import (
    build_audit_context,
    create_operation_log,
)
from apps.rbac.permissions import HasRBACPermission
from common.api.pagination import StandardPageNumberPagination
from common.api.responses import CustomResponse


class ImageAssetListCreateView(APIView):
    """查看和上传图片资源。"""

    permission_classes = [
        IsAuthenticated,
        HasRBACPermission,
    ]
    permission_map = {
        "GET": "assets.view",
        "POST": "assets.upload",
    }

    def get(self, request):
        """查询、筛选并分页返回图片资源。"""
        query_serializer = ImageAssetQuerySerializer(
            data=request.query_params,
        )
        query_serializer.is_valid(raise_exception=True)

        # 一次带出上传人，避免列表序列化时为每张图片单独查询用户表。
        image_assets = ImageAsset.objects.select_related(
            "uploaded_by",
        ).order_by(
            "-created_at",
            "-id",
        )

        keyword = query_serializer.validated_data.get(
            "keyword",
            "",
        )
        image_format = query_serializer.validated_data.get(
            "image_format",
        )
        uploaded_by_id = query_serializer.validated_data.get(
            "uploaded_by_id",
        )
        created_after = query_serializer.validated_data.get(
            "created_after",
        )
        created_before = query_serializer.validated_data.get(
            "created_before",
        )

        # 所有筛选集中在同一个列表接口，前端不需要为不同条件调用多套地址。
        if keyword:
            image_assets = image_assets.filter(
                Q(original_filename__icontains=keyword)
            )

        if image_format:
            image_assets = image_assets.filter(
                image_format=image_format,
            )

        if uploaded_by_id is not None:
            image_assets = image_assets.filter(
                uploaded_by_id=uploaded_by_id,
            )

        if created_after:
            image_assets = image_assets.filter(
                created_at__gte=created_after,
            )

        if created_before:
            image_assets = image_assets.filter(
                created_at__lte=created_before,
            )

        paginator = StandardPageNumberPagination()
        page_data = paginator.paginate_queryset(
            image_assets,
            request,
            view=self,
        )
        serializer = ImageAssetInfoSerializer(
            page_data,
            many=True,
            context={"request": request},
        )

        return paginator.get_paginated_response(
            serializer.data,
        )

    def post(self, request):
        """上传一张公共图片。"""
        # 审计上下文包含请求地址、方法和 IP，由服务层与上传日志一起保存。
        serializer = ImageAssetUploadSerializer(
            data=request.data,
            context={
                "request": request,
                "audit_context": build_audit_context(request),
            },
        )
        serializer.is_valid(raise_exception=True)
        image_asset = serializer.save()

        return CustomResponse(
            data=ImageAssetInfoSerializer(
                image_asset,
                context={"request": request},
            ).data,
            message="图片上传成功。",
            status=status.HTTP_201_CREATED,
        )


class ImageAssetDetailView(APIView):
    """查看和删除单张图片资源。"""

    permission_classes = [
        IsAuthenticated,
        HasRBACPermission,
    ]
    permission_map = {
        "GET": "assets.view",
        "DELETE": "assets.delete",
    }

    def get(self, request, image_asset_id):
        """返回图片资源详情。"""
        image_asset = get_object_or_404(
            ImageAsset.objects.select_related(
                "uploaded_by",
            ),
            pk=image_asset_id,
        )

        return CustomResponse(
            data=ImageAssetInfoSerializer(
                image_asset,
                context={"request": request},
            ).data,
            message="获取图片资源成功。",
            status=status.HTTP_200_OK,
        )

    def delete(self, request, image_asset_id):
        """删除没有被其他业务引用的图片资源。"""
        # 先取快照是为了业务失败时仍能写出可读的审计日志。
        image_asset = get_object_or_404(
            ImageAsset,
            pk=image_asset_id,
        )
        audit_context = build_audit_context(request)

        try:
            delete_image_asset(
                image_asset_id=image_asset_id,
                operator=request.user,
                audit_context=audit_context,
            )
        except ImageAssetManageError as exc:
            # “正在使用”属于需要追溯的业务拒绝，不能只给前端报错而不留日志。
            if exc.code == "asset_in_use":
                create_operation_log(
                    operator=request.user,
                    module="assets",
                    action="assets.delete",
                    action_name="删除图片资源",
                    summary=(
                        "删除图片资源 "
                        f"{image_asset.original_filename} 失败。"
                    ),
                    target_type="image_asset",
                    target_id=image_asset.pk,
                    target_name=image_asset.original_filename,
                    changes={},
                    result=OperationLog.Result.FAILED,
                    failure_code=exc.code,
                    failure_message=exc.message,
                    audit_context=audit_context,
                )

            # 转成 DRF 校验错误后，会由全局渲染器包装成统一失败响应。
            raise ValidationError(
                {
                    "code": exc.code,
                    "message": exc.message,
                }
            ) from exc

        return CustomResponse(
            data=None,
            message="图片删除成功。",
            status=status.HTTP_200_OK,
        )
